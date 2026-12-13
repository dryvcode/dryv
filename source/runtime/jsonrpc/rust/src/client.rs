//! The client side: correlation, events, progress, cancellation, timeouts and the handshake.

use std::collections::HashMap;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use futures_util::StreamExt;
use serde::de::DeserializeOwned;
use serde::Serialize;
use serde_json::{json, Value};
use tokio::io::AsyncWriteExt;
use tokio::process::Child;
use tokio::sync::{mpsc, oneshot};
use tokio_util::sync::CancellationToken;

use crate::error::{self, RpcError, RpcResult};
use crate::framing::{self, Parsed};
use crate::protocol::{
    self, InitializeParams, InitializeResult, PeerInfo, Progress, SubscribeParams, SubscribeResult,
    METHOD_CANCEL, METHOD_EVENT, METHOD_INITIALIZE, METHOD_INITIALIZED, METHOD_PROGRESS,
    METHOD_SUBSCRIBE, PROTOCOL_VERSION,
};
use crate::transport::{self, Duplex};

pub struct ClientConfig {
    pub client: PeerInfo,
    /// The local access token the daemon issued.
    pub token: Option<String>,
}

impl Default for ClientConfig {
    fn default() -> Self {
        Self {
            client: PeerInfo {
                name: "dryv-jsonrpc-client".into(),
                version: "0.1.0".into(),
            },
            token: None,
        }
    }
}

#[derive(Default)]
pub struct CallOptions {
    /// Cancelling sends `cancel` and resolves the call with error 1001.
    pub cancel: Option<CancellationToken>,
    /// Resolves with the local timeout error and sends `cancel` after this long.
    pub timeout: Option<Duration>,
    /// Receives `progress` notifications for this request.
    pub on_progress: Option<Arc<dyn Fn(Progress) + Send + Sync>>,
}

type EventHandler = Arc<dyn Fn(Value) + Send + Sync>;

struct Pending {
    reply: oneshot::Sender<RpcResult<Value>>,
    on_progress: Option<Arc<dyn Fn(Progress) + Send + Sync>>,
}

struct Inner {
    tx: Mutex<Option<mpsc::UnboundedSender<String>>>,
    pending: Mutex<HashMap<u64, Pending>>,
    subscriptions: Mutex<HashMap<String, Vec<(u64, EventHandler)>>>,
    next_id: AtomicU64,
    next_subscription: AtomicU64,
    closed: AtomicBool,
    daemon: Mutex<Option<InitializeResult>>,
    last_seq: AtomicU64,
}

impl Inner {
    fn send(&self, message: &Value) -> RpcResult<()> {
        let guard = self.tx.lock().unwrap();
        let tx = guard.as_ref().ok_or_else(closed_error)?;
        tx.send(framing::encode(message))
            .map_err(|_| closed_error())
    }

    fn close_pending(&self) {
        self.closed.store(true, Ordering::SeqCst);
        let pending: Vec<_> = self.pending.lock().unwrap().drain().collect();
        for (_, entry) in pending {
            let _ = entry.reply.send(Err(closed_error()));
        }
    }
}

fn closed_error() -> RpcError {
    RpcError::new(error::CONNECTION_CLOSED, "connection closed")
}

/// A JSON-RPC client over any duplex transport. Create it, then call `initialize()`.
pub struct RpcClient {
    inner: Arc<Inner>,
    config: ClientConfig,
    child: tokio::sync::Mutex<Option<Child>>,
}

/// Unsubscribes when dropped. Call `detach` to keep the subscription for the client's lifetime.
pub struct Subscription {
    inner: Option<Arc<Inner>>,
    event: String,
    id: u64,
}

impl Subscription {
    pub fn detach(mut self) {
        self.inner = None;
    }
}

impl Drop for Subscription {
    fn drop(&mut self) {
        if let Some(inner) = &self.inner {
            if let Some(list) = inner.subscriptions.lock().unwrap().get_mut(&self.event) {
                list.retain(|(id, _)| *id != self.id);
            }
        }
    }
}

impl RpcClient {
    /// Builds a client on an existing duplex transport.
    pub fn new(duplex: Duplex, config: ClientConfig) -> Self {
        let Duplex {
            reader,
            mut writer,
            child,
        } = duplex;
        let (tx, mut rx) = mpsc::unbounded_channel::<String>();
        let inner = Arc::new(Inner {
            tx: Mutex::new(Some(tx)),
            pending: Mutex::default(),
            subscriptions: Mutex::default(),
            next_id: AtomicU64::new(1),
            next_subscription: AtomicU64::new(1),
            closed: AtomicBool::new(false),
            daemon: Mutex::new(None),
            last_seq: AtomicU64::new(0),
        });
        tokio::spawn(async move {
            while let Some(line) = rx.recv().await {
                if writer.write_all(line.as_bytes()).await.is_err() || writer.flush().await.is_err()
                {
                    break;
                }
            }
            let _ = writer.shutdown().await;
        });
        let reading = Arc::clone(&inner);
        tokio::spawn(async move {
            let mut lines = framing::lines(reader);
            while let Some(Ok(line)) = lines.next().await {
                if !line.trim().is_empty() {
                    receive(&reading, &line);
                }
            }
            reading.close_pending();
        });
        Self {
            inner,
            config,
            child: tokio::sync::Mutex::new(child),
        }
    }

    /// Runs the daemon as a child process and talks to it over stdio.
    pub fn spawn(command: &str, args: &[String], config: ClientConfig) -> std::io::Result<Self> {
        Ok(Self::new(transport::spawn_child(command, args)?, config))
    }

    /// Connects to a Unix socket path or a Windows named pipe path.
    pub async fn connect(path: &str, config: ClientConfig) -> std::io::Result<Self> {
        Ok(Self::new(transport::connect(path).await?, config))
    }

    /// The handshake result, after `initialize()`.
    pub fn daemon(&self) -> Option<InitializeResult> {
        self.inner.daemon.lock().unwrap().clone()
    }

    /// `initialize`, then the `initialized` notification.
    pub async fn initialize(&self) -> RpcResult<InitializeResult> {
        let params = InitializeParams {
            protocol_version: PROTOCOL_VERSION.to_owned(),
            client: self.config.client.clone(),
            token: self.config.token.clone(),
        };
        let result: InitializeResult = self
            .call(METHOD_INITIALIZE, &params, CallOptions::default())
            .await?;
        if result.protocol_version != PROTOCOL_VERSION {
            self.close().await;
            return Err(RpcError::new(
                error::PROTOCOL_MISMATCH,
                format!(
                    "daemon speaks protocol {}, client speaks {PROTOCOL_VERSION}",
                    result.protocol_version
                ),
            ));
        }
        *self.inner.daemon.lock().unwrap() = Some(result.clone());
        self.inner
            .send(&protocol::notification(METHOD_INITIALIZED, None))?;
        Ok(result)
    }

    /// Follows the daemon's Events, including those other clients cause. To resume after a
    /// reconnect, pass the previous `last_event_seq` as `after` with its `epoch`.
    pub async fn watch(&self, params: SubscribeParams) -> RpcResult<SubscribeResult> {
        self.call(METHOD_SUBSCRIBE, &params, CallOptions::default())
            .await
    }

    /// The sequence number of the newest Event received.
    pub fn last_event_seq(&self) -> u64 {
        self.inner.last_seq.load(Ordering::SeqCst)
    }

    /// Calls a method with typed params and a typed result.
    pub async fn call<P: Serialize + ?Sized, R: DeserializeOwned>(
        &self,
        method: &str,
        params: &P,
        options: CallOptions,
    ) -> RpcResult<R> {
        let params =
            serde_json::to_value(params).map_err(|error| RpcError::internal(error.to_string()))?;
        let result = self.call_value(method, params, options).await?;
        serde_json::from_value(result)
            .map_err(|error| RpcError::internal(format!("unexpected result: {error}")))
    }

    /// Calls a method with raw JSON. `Value::Null` params are omitted.
    pub async fn call_value(
        &self,
        method: &str,
        params: Value,
        options: CallOptions,
    ) -> RpcResult<Value> {
        if self.inner.closed.load(Ordering::SeqCst) {
            return Err(closed_error());
        }
        if options
            .cancel
            .as_ref()
            .is_some_and(CancellationToken::is_cancelled)
        {
            return Err(RpcError::cancelled());
        }
        let id = self.inner.next_id.fetch_add(1, Ordering::SeqCst);
        let (reply, response) = oneshot::channel();
        self.inner.pending.lock().unwrap().insert(
            id,
            Pending {
                reply,
                on_progress: options.on_progress.clone(),
            },
        );
        let mut request = json!({ "jsonrpc": "2.0", "id": id, "method": method });
        if !params.is_null() {
            request["params"] = params;
        }
        if let Err(error) = self.inner.send(&request) {
            self.inner.pending.lock().unwrap().remove(&id);
            return Err(error);
        }
        let cancelled = async {
            match &options.cancel {
                Some(token) => token.cancelled().await,
                None => std::future::pending().await,
            }
        };
        let timeout = async {
            match options.timeout {
                Some(duration) => tokio::time::sleep(duration).await,
                None => std::future::pending().await,
            }
        };
        let outcome = tokio::select! {
            result = response => result.unwrap_or_else(|_| Err(closed_error())),
            () = cancelled => Err(RpcError::cancelled()),
            () = timeout => Err(RpcError::new(error::TIMEOUT, format!("{method} timed out"))),
        };
        if let Err(error) = &outcome {
            let local = error.code == error::CANCELLED || error.code == error::TIMEOUT;
            if local && self.inner.pending.lock().unwrap().remove(&id).is_some() {
                let _ = self.inner.send(&protocol::notification(
                    METHOD_CANCEL,
                    Some(json!({ "id": id })),
                ));
            }
        }
        outcome
    }

    /// Sends a notification (no response).
    pub fn notify(&self, method: &str, params: Value) -> RpcResult<()> {
        self.inner.send(&protocol::notification(
            method,
            if params.is_null() { None } else { Some(params) },
        ))
    }

    /// Subscribes to one Event (the `event` notification whose `params.event` is `event`).
    pub fn subscribe<P, F>(&self, event: &str, handler: F) -> Subscription
    where
        P: DeserializeOwned + 'static,
        F: Fn(P) + Send + Sync + 'static,
    {
        let id = self.inner.next_subscription.fetch_add(1, Ordering::SeqCst);
        let wrapped: EventHandler = Arc::new(move |payload| {
            if let Ok(payload) = serde_json::from_value::<P>(payload) {
                handler(payload);
            }
        });
        self.inner
            .subscriptions
            .lock()
            .unwrap()
            .entry(event.to_owned())
            .or_default()
            .push((id, wrapped));
        Subscription {
            inner: Some(Arc::clone(&self.inner)),
            event: event.to_owned(),
            id,
        }
    }

    /// Ends the session: asks a spawned daemon to exit by closing its stdin, and kills it after two seconds.
    pub async fn close(&self) {
        self.inner.tx.lock().unwrap().take();
        let child = self.child.lock().await.take();
        if let Some(mut child) = child {
            if tokio::time::timeout(Duration::from_secs(2), child.wait())
                .await
                .is_err()
            {
                let _ = child.kill().await;
            }
        }
        self.inner.close_pending();
    }
}

fn receive(inner: &Arc<Inner>, line: &str) {
    let Parsed::Object(message) = framing::parse(line) else {
        return;
    };
    if let Some(method) = message.get("method").and_then(Value::as_str) {
        let params = message.get("params").cloned().unwrap_or(Value::Null);
        if message.get("id").is_some_and(|id| !id.is_null()) {
            // The daemon asked us something. Clients expose no methods.
            let id = message["id"].clone();
            let _ = inner.send(&protocol::error_response(
                &id,
                &RpcError::new(
                    error::METHOD_NOT_FOUND,
                    format!("client has no method {method}"),
                ),
            ));
            return;
        }
        if method == METHOD_EVENT {
            if let Some(seq) = params.get("seq").and_then(Value::as_u64) {
                inner.last_seq.fetch_max(seq, Ordering::SeqCst);
            }
            if let Some(event) = params.get("event").and_then(Value::as_str) {
                let handlers: Vec<EventHandler> = inner
                    .subscriptions
                    .lock()
                    .unwrap()
                    .get(event)
                    .map(|list| {
                        list.iter()
                            .map(|(_, handler)| Arc::clone(handler))
                            .collect()
                    })
                    .unwrap_or_default();
                for handler in handlers {
                    handler(params.get("payload").cloned().unwrap_or(Value::Null));
                }
            }
        } else if method == METHOD_PROGRESS {
            if let Some(id) = params.get("id").and_then(Value::as_u64) {
                let callback = inner
                    .pending
                    .lock()
                    .unwrap()
                    .get(&id)
                    .and_then(|entry| entry.on_progress.clone());
                if let (Some(callback), Ok(progress)) =
                    (callback, serde_json::from_value::<Progress>(params))
                {
                    callback(progress);
                }
            }
        }
        return;
    }
    let Some(id) = message.get("id").and_then(Value::as_u64) else {
        return;
    };
    let Some(entry) = inner.pending.lock().unwrap().remove(&id) else {
        return;
    }; // late reply to a cancelled call
    let outcome = match message.get("error") {
        Some(error) => Err(serde_json::from_value::<RpcError>(error.clone())
            .unwrap_or_else(|_| RpcError::internal("malformed error"))),
        None => Ok(message.get("result").cloned().unwrap_or(Value::Null)),
    };
    let _ = entry.reply.send(outcome);
}
