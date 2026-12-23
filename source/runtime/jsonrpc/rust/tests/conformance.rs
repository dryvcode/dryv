use std::path::PathBuf;
use std::sync::Arc;
use std::time::Duration;

use dryv_jsonrpc_runtime::error::{
    BUSY, CANCELLED, CONNECTION_CLOSED, FAILURE, NOT_AVAILABLE, NOT_INITIALIZED, PROTOCOL_MISMATCH,
    TIMEOUT, UNAUTHORIZED,
};
use dryv_jsonrpc_runtime::protocol::SubscribeParams;
use dryv_jsonrpc_runtime::server::{serve, serve_socket, ServerConfig};
use dryv_jsonrpc_runtime::testing::{FixtureHandler, FIXTURE_TOKEN};
use dryv_jsonrpc_runtime::{
    CallOptions, CancellationToken, ClientConfig, EventHub, Progress, RpcClient,
};
use serde_json::{json, Value};
use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader};

fn config() -> ServerConfig {
    ServerConfig {
        daemon_version: "0.1.0".into(),
        token: Some(FIXTURE_TOKEN.into()),
        ..ServerConfig::default()
    }
}

fn client_config(token: &str) -> ClientConfig {
    ClientConfig {
        token: Some(token.into()),
        ..ClientConfig::default()
    }
}

/// Runs one shared transcript against a fresh session of the Rust server.
async fn run_transcript(path: PathBuf) {
    let transcript: Value = serde_json::from_str(&std::fs::read_to_string(&path).unwrap()).unwrap();
    let (client_end, server_end) = tokio::io::duplex(64 * 1024);
    let (server_read, server_write) = tokio::io::split(server_end);
    let server = tokio::spawn(async move {
        serve(
            Arc::new(FixtureHandler),
            server_read,
            server_write,
            &config(),
        )
        .await
    });
    let (read, mut write) = tokio::io::split(client_end);
    let mut lines = BufReader::new(read).lines();
    for (index, step) in transcript["steps"].as_array().unwrap().iter().enumerate() {
        if let Some(send) = step.get("send") {
            let line = send
                .as_str()
                .map_or_else(|| send.to_string(), str::to_owned);
            write
                .write_all(format!("{line}\n").as_bytes())
                .await
                .unwrap();
        } else {
            let got = tokio::time::timeout(Duration::from_secs(5), lines.next_line())
                .await
                .unwrap()
                .unwrap();
            let got: Value = serde_json::from_str(&got.expect("daemon closed early")).unwrap();
            let mut got = got;
            if step["recv"]["error"]["message"] == "*" && got["error"].is_object() {
                got["error"]["message"] = json!("*");
            }
            assert_eq!(got, step["recv"], "{}: step {index}", path.display());
        }
    }
    drop(write);
    drop(lines);
    let _ = tokio::time::timeout(Duration::from_secs(5), server).await;
}

#[tokio::test]
async fn shared_transcripts_pass_against_the_rust_server() {
    let dir = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../transcripts");
    let mut count = 0;
    for entry in std::fs::read_dir(dir).unwrap() {
        let path = entry.unwrap().path();
        if path.extension().is_some_and(|ext| ext == "json") {
            run_transcript(path).await;
            count += 1;
        }
    }
    assert!(count >= 6);
}

async fn socket_pair() -> (RpcClient, PathBuf) {
    configured_pair(config()).await
}

async fn configured_pair(server: ServerConfig) -> (RpcClient, PathBuf) {
    let dir =
        std::env::temp_dir().join(format!("dryv-rs-{}-{}", std::process::id(), rand_suffix()));
    std::fs::create_dir_all(&dir).unwrap();
    let path = dir.join("d.sock");
    let listen_path = path.to_str().unwrap().to_owned();
    tokio::spawn(async move {
        serve_socket(Arc::new(FixtureHandler), &listen_path, Arc::new(server)).await
    });
    for _ in 0..100 {
        if path.exists() {
            break;
        }
        tokio::time::sleep(Duration::from_millis(20)).await;
    }
    let client = RpcClient::connect(path.to_str().unwrap(), client_config(FIXTURE_TOKEN))
        .await
        .unwrap();
    (client, dir)
}

#[tokio::test]
async fn agent_port_dispatches_registered_operations_only_after_initialize() {
    let (client, dir) = configured_pair(ServerConfig {
        agent_enabled: true,
        ..config()
    })
    .await;
    let call = || client.call::<Value, String>("agent.run", &Value::Null, CallOptions::default());
    assert_eq!(call().await.unwrap_err().code, NOT_INITIALIZED);
    client.initialize().await.unwrap();
    assert_eq!(call().await.unwrap(), "dispatched");
    let unknown = client
        .call::<Value, Value>("agent.unknown", &Value::Null, CallOptions::default())
        .await;
    assert_eq!(
        unknown.unwrap_err().code,
        dryv_jsonrpc_runtime::error::METHOD_NOT_FOUND
    );
    drop(client);
    let _ = std::fs::remove_dir_all(dir);
}

fn rand_suffix() -> u128 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap()
        .as_nanos()
}

#[tokio::test]
async fn client_and_server_agree_over_a_local_socket() {
    let (client, dir) = socket_pair().await;
    let result = client
        .call::<Value, Value>("users.get", &json!({ "id": "u1" }), CallOptions::default())
        .await;
    assert_eq!(result.unwrap_err().code, NOT_INITIALIZED);
    let info = client.initialize().await.unwrap();
    assert_eq!(info.daemon_version, "0.1.0");

    let user: Value = client
        .call("users.get", &json!({ "id": "u1" }), CallOptions::default())
        .await
        .unwrap();
    assert_eq!(user["displayName"], "Ada");

    let failure = client
        .call::<Value, Value>("users.get", &json!({ "id": "x" }), CallOptions::default())
        .await
        .unwrap_err();
    assert_eq!(failure.code, FAILURE);
    assert!(failure.is("user_not_found"));
    assert_eq!(failure.payload(), Some(&json!("x")));

    let agent = client
        .call::<Value, Value>("agent.run", &json!({}), CallOptions::default())
        .await
        .unwrap_err();
    assert_eq!(agent.code, NOT_AVAILABLE);

    let seen = Arc::new(std::sync::Mutex::new(Vec::<String>::new()));
    let sink = Arc::clone(&seen);
    let subscription = client.subscribe::<Value, _>("UserCreated", move |payload| {
        sink.lock()
            .unwrap()
            .push(payload["id"].as_str().unwrap().to_owned())
    });
    client
        .call::<Value, Value>(
            "users.touch",
            &json!({ "id": "u9", "reason": "r" }),
            CallOptions::default(),
        )
        .await
        .unwrap();
    drop(subscription);
    client
        .call::<Value, Value>(
            "users.touch",
            &json!({ "id": "u10", "reason": "r" }),
            CallOptions::default(),
        )
        .await
        .unwrap();
    tokio::time::sleep(Duration::from_millis(50)).await;
    assert_eq!(*seen.lock().unwrap(), vec!["u9".to_owned()]);

    let progress = Arc::new(std::sync::Mutex::new(Vec::<Progress>::new()));
    let sink = Arc::clone(&progress);
    let options = CallOptions {
        on_progress: Some(Arc::new(move |p| sink.lock().unwrap().push(p))),
        ..CallOptions::default()
    };
    client
        .call::<Value, Value>("work", &json!({}), options)
        .await
        .unwrap();
    assert_eq!(progress.lock().unwrap().len(), 1);

    client.close().await;
    let _ = std::fs::remove_dir_all(dir);
}

#[tokio::test]
async fn cancellation_and_timeouts_resolve_calls() {
    let (client, dir) = socket_pair().await;
    client.initialize().await.unwrap();
    let token = CancellationToken::new();
    let canceller = token.clone();
    tokio::spawn(async move {
        tokio::time::sleep(Duration::from_millis(30)).await;
        canceller.cancel();
    });
    let error = client
        .call::<Value, Value>(
            "slow",
            &json!({}),
            CallOptions {
                cancel: Some(token),
                ..CallOptions::default()
            },
        )
        .await
        .unwrap_err();
    assert_eq!(error.code, CANCELLED);
    let error = client
        .call::<Value, Value>(
            "slow",
            &json!({}),
            CallOptions {
                timeout: Some(Duration::from_millis(30)),
                ..CallOptions::default()
            },
        )
        .await
        .unwrap_err();
    assert_eq!(error.code, TIMEOUT);
    // The session is still healthy after both.
    client
        .call::<Value, Value>("system.ping", &json!({}), CallOptions::default())
        .await
        .unwrap();
    client.close().await;
    let _ = std::fs::remove_dir_all(dir);
}

#[tokio::test]
async fn a_wrong_token_is_unauthorized() {
    let (client, dir) = socket_pair().await;
    drop(client);
    let path = dir.join("d.sock");
    let client = RpcClient::connect(path.to_str().unwrap(), client_config("wrong"))
        .await
        .unwrap();
    assert_eq!(client.initialize().await.unwrap_err().code, UNAUTHORIZED);
    let _ = std::fs::remove_dir_all(dir);
}

#[tokio::test]
async fn a_spawned_daemon_serves_over_stdio_and_exits_on_close() {
    let client = RpcClient::spawn(
        env!("CARGO_BIN_EXE_dryv-fixture-daemon"),
        &[],
        client_config(FIXTURE_TOKEN),
    )
    .unwrap();
    client.initialize().await.unwrap();
    let ping: Value = client
        .call("system.ping", &json!({}), CallOptions::default())
        .await
        .unwrap();
    assert_eq!(ping, Value::Null);
    client.close().await;
    let error = client
        .call::<Value, Value>("system.ping", &json!({}), CallOptions::default())
        .await
        .unwrap_err();
    assert_eq!(error.code, CONNECTION_CLOSED);
}

async fn connected(path: &str, name: &str) -> RpcClient {
    let mut config = client_config(FIXTURE_TOKEN);
    config.client.name = name.into();
    let client = RpcClient::connect(path, config).await.unwrap();
    client.initialize().await.unwrap();
    client
}

fn record(client: &RpcClient) -> Arc<std::sync::Mutex<Vec<String>>> {
    let seen = Arc::new(std::sync::Mutex::new(Vec::<String>::new()));
    let sink = Arc::clone(&seen);
    client
        .subscribe::<Value, _>("UserCreated", move |payload| {
            sink.lock()
                .unwrap()
                .push(payload["id"].as_str().unwrap().to_owned())
        })
        .detach();
    seen
}

async fn touch(client: &RpcClient, id: &str) {
    client
        .call::<Value, Value>(
            "users.touch",
            &json!({ "id": id, "reason": "r" }),
            CallOptions::default(),
        )
        .await
        .unwrap();
}

#[tokio::test]
async fn a_second_client_watches_and_resumes_after_disconnecting() {
    let (worker, dir) = socket_pair().await;
    worker.initialize().await.unwrap();
    let path = dir.join("d.sock");
    let path = path.to_str().unwrap();

    let watcher = connected(path, "watcher").await;
    let seen = record(&watcher);
    let started = watcher.watch(SubscribeParams::default()).await.unwrap();
    touch(&worker, "first").await;
    tokio::time::sleep(Duration::from_millis(50)).await;
    assert_eq!(*seen.lock().unwrap(), vec!["first".to_owned()]);
    let after = watcher.last_event_seq();
    watcher.close().await;

    touch(&worker, "missed").await;
    let watcher = connected(path, "watcher").await;
    let seen = record(&watcher);
    let resumed = watcher
        .watch(SubscribeParams {
            after: Some(after),
            epoch: Some(started.epoch.clone()),
            ..SubscribeParams::default()
        })
        .await
        .unwrap();
    assert!(!resumed.truncated);
    touch(&worker, "live").await;
    tokio::time::sleep(Duration::from_millis(50)).await;
    assert_eq!(
        *seen.lock().unwrap(),
        vec!["missed".to_owned(), "live".to_owned()]
    );

    let restarted = watcher
        .watch(SubscribeParams {
            after: Some(after),
            epoch: Some("another-daemon".into()),
            ..SubscribeParams::default()
        })
        .await
        .unwrap();
    assert!(restarted.truncated);
    watcher.close().await;
    worker.close().await;
    let _ = std::fs::remove_dir_all(dir);
}

#[tokio::test]
async fn limits_versions_and_finished_work_are_reported_truthfully() {
    let (client_end, server_end) = tokio::io::duplex(64 * 1024);
    let (server_read, server_write) = tokio::io::split(server_end);
    let server = tokio::spawn(async move {
        let config = ServerConfig {
            max_in_flight: 1,
            ..config()
        };
        serve(Arc::new(FixtureHandler), server_read, server_write, &config).await
    });
    let (read, mut write) = tokio::io::split(client_end);
    let mut lines = BufReader::new(read).lines();
    let initialize = |version: &str| {
        json!({ "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocol_version": version,
            "client": { "name": "t", "version": "1" },
            "token": FIXTURE_TOKEN } })
    };
    let mut send = async |message: Value| {
        write
            .write_all(format!("{message}\n").as_bytes())
            .await
            .unwrap();
    };
    let mut next = async || -> Value {
        serde_json::from_str(&lines.next_line().await.unwrap().unwrap()).unwrap()
    };
    send(initialize("1")).await;
    next().await;
    send(json!({ "jsonrpc": "2.0", "id": 2, "method": "slow" })).await;
    send(json!({ "jsonrpc": "2.0", "id": 3, "method": "system.ping" })).await;
    assert_eq!(next().await["error"]["code"], json!(BUSY));
    send(json!({ "jsonrpc": "2.0", "method": "cancel", "params": { "id": 2 } })).await;
    assert_eq!(next().await["error"]["code"], json!(CANCELLED));
    send(initialize("999")).await;
    assert_eq!(next().await["error"]["code"], json!(PROTOCOL_MISMATCH));
    let _ = tokio::time::timeout(Duration::from_secs(5), server).await;
}

#[tokio::test]
async fn subscribers_only_receive_their_scopes_live_and_replayed() {
    let dir = std::env::temp_dir().join(format!("dryv-rs-scope-{}", rand_suffix()));
    std::fs::create_dir_all(&dir).unwrap();
    let path = dir.join("d.sock");
    let listen = path.to_str().unwrap().to_owned();
    let hub = Arc::<EventHub>::default();
    let served = ServerConfig {
        events: Arc::clone(&hub),
        ..config()
    };
    tokio::spawn(
        async move { serve_socket(Arc::new(FixtureHandler), &listen, Arc::new(served)).await },
    );
    for _ in 0..100 {
        if path.exists() {
            break;
        }
        tokio::time::sleep(Duration::from_millis(20)).await;
    }
    let path = path.to_str().unwrap();
    let follow = |scope: &str| SubscribeParams {
        scopes: Some(vec![scope.to_owned()]),
        ..SubscribeParams::default()
    };
    let publish =
        |scope: &str, id: &str| hub.publish_scoped("UserCreated", scope, &json!({ "id": id }));
    let settle = || tokio::time::sleep(Duration::from_millis(50));

    let left = connected(path, "left").await;
    let right = connected(path, "right").await;
    let (seen_left, seen_right) = (record(&left), record(&right));
    let started = left.watch(follow("one")).await.unwrap();
    right.watch(follow("two")).await.unwrap();
    publish("one", "a");
    publish("two", "b");
    hub.publish("UserCreated", &json!({ "id": "all" }));
    settle().await;
    assert_eq!(*seen_left.lock().unwrap(), ["a", "all"]);
    assert_eq!(*seen_right.lock().unwrap(), ["b", "all"]);

    let after = left.last_event_seq();
    left.close().await;
    publish("one", "missed");
    publish("two", "other");
    let left = connected(path, "left").await;
    let seen_left = record(&left);
    left.watch(SubscribeParams {
        after: Some(after),
        epoch: Some(started.epoch),
        ..follow("one")
    })
    .await
    .unwrap();
    publish("two", "still-other");
    publish("one", "live");
    settle().await;
    assert_eq!(*seen_left.lock().unwrap(), ["missed", "live"]);
    left.close().await;
    right.close().await;
    let _ = std::fs::remove_dir_all(dir);
}

#[tokio::test]
async fn server_authority_limits_live_and_replayed_events_after_revocation() {
    use std::sync::atomic::{AtomicBool, Ordering};

    let hub = Arc::<EventHub>::default();
    let grant = Arc::new(AtomicBool::new(true));
    let current = grant.clone();
    let (client, dir) = configured_pair(ServerConfig {
        events: hub.clone(),
        event_access: Some(Arc::new(move |event, scope| {
            event == "UserCreated"
                && (scope == Some("public")
                    || (scope == Some("one") && current.load(Ordering::SeqCst)))
        })),
        ..config()
    })
    .await;
    client.initialize().await.unwrap();
    let seen = record(&client);
    let started = client.watch(SubscribeParams::default()).await.unwrap();
    let publish =
        |scope: &str, id: &str| hub.publish_scoped("UserCreated", scope, &json!({ "id": id }));
    publish("one", "allowed");
    publish("two", "denied");
    grant.store(false, Ordering::SeqCst);
    publish("one", "revoked");
    hub.publish("UserCreated", &json!({ "id": "unscoped" }));
    publish("public", "barrier");
    // The response follows all previously queued notifications.
    let future = client
        .watch(SubscribeParams {
            after: Some(u64::MAX),
            epoch: Some(started.epoch.clone()),
            ..SubscribeParams::default()
        })
        .await
        .unwrap();
    assert!(future.truncated);
    assert_eq!(*seen.lock().unwrap(), ["allowed", "barrier"]);
    client.close().await;

    let resumed = connected(dir.join("d.sock").to_str().unwrap(), "new-name").await;
    let replay = record(&resumed);
    let result = resumed
        .watch(SubscribeParams {
            after: Some(started.seq),
            epoch: Some(started.epoch),
            scopes: Some(vec!["public".into(), "one".into(), "two".into()]),
            ..SubscribeParams::default()
        })
        .await
        .unwrap();
    assert!(!result.truncated);
    publish("one", "still-denied");
    publish("public", "live");
    resumed.watch(SubscribeParams::default()).await.unwrap();
    assert_eq!(*replay.lock().unwrap(), ["barrier", "live"]);
    resumed.close().await;
    std::fs::remove_dir_all(dir).unwrap();
}
