//! The daemon side: one session per connection, a dispatcher hook, event and progress emission,
//! cancellation, the handshake and error mapping.

use std::collections::HashMap;
use std::future::Future;
use std::pin::Pin;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};

use futures_util::StreamExt;
use serde::Serialize;
use serde_json::{json, Map, Value};
use tokio::io::{AsyncRead, AsyncWrite, AsyncWriteExt};
use tokio::sync::mpsc;
use tokio_util::sync::CancellationToken;

use crate::error::{self, RpcError, RpcResult};
use crate::framing::{self, Parsed};
use crate::hub::{EventAccess, EventHub, Session};
use crate::protocol::{
    self, InitializeParams, InitializeResult, PeerInfo, Progress, SubscribeParams, AGENT_NAMESPACE,
    METHOD_CANCEL, METHOD_INITIALIZE, METHOD_INITIALIZED, METHOD_PROGRESS, METHOD_SUBSCRIBE,
    PROTOCOL_VERSION,
};
use crate::transport::{Duplex, Listener};

pub type BoxFuture<T> = Pin<Box<dyn Future<Output = T> + Send + 'static>>;

/// Runs the daemon's Operations. Generated code implements it with a `match` on the method.
pub trait Handler: Send + Sync + 'static {
    /// Handle one request. An unknown method is `RpcError::new(METHOD_NOT_FOUND, ..)`.
    fn call(
        &self,
        method: String,
        params: Value,
        context: CallContext,
    ) -> BoxFuture<RpcResult<Value>>;
}

/// Lines a session may have waiting to be written.
const QUEUE: usize = 1024;

pub struct ServerConfig {
    pub daemon_version: String,
    /// Dispatch the reserved agent namespace only when the host implements that port.
    pub agent_enabled: bool,
    /// The local access token clients must present. `None` accepts any client.
    pub token: Option<String>,
    /// Requests one session may have running at once.
    pub max_in_flight: usize,
    /// The daemon's Events. Keep a clone to publish from background work.
    pub events: Arc<EventHub>,
    /// None trusts every authenticated connection with all events in this hub.
    /// Supply per-session authority through serve when connections have different grants.
    pub event_access: Option<EventAccess>,
}

impl Default for ServerConfig {
    fn default() -> Self {
        Self {
            daemon_version: String::new(),
            agent_enabled: false,
            token: None,
            max_in_flight: 64,
            events: Arc::default(),
            event_access: None,
        }
    }
}

/// What a handler gets besides its params.
#[derive(Clone)]
pub struct CallContext {
    pub id: Value,
    /// Cancelled when the client sends `cancel` for this request or the session ends.
    pub cancel: CancellationToken,
    /// Who is calling, as it introduced itself in `initialize`.
    pub client: PeerInfo,
    principal: Option<String>,
    session: Option<Session>,
    events: Arc<EventHub>,
}

impl CallContext {
    /// A local call has cancellation and publishes to authorized watchers, without
    /// an implicit subscriber or a transport progress queue. Peer metadata is
    /// descriptive only and must never supply the authenticated principal.
    pub fn local(client: PeerInfo, cancel: CancellationToken, events: Arc<EventHub>) -> Self {
        Self { id: Value::Null, cancel, client, principal: None, session: None, events }
    }

    /// Identity established by the dispatcher's live authority, never by initialize.
    pub fn principal(&self) -> Option<&str> {
        self.principal.as_deref()
    }

    /// Replace the identity for this invocation after evaluating the current session.
    pub fn with_principal(mut self, principal: Option<String>) -> Self {
        self.principal = principal;
        self
    }

    /// Publishes an Event: watching sessions get it, and so does the caller; `event` is its
    /// registry name.
    pub fn emit<T: Serialize>(&self, event: &str, payload: &T) {
        self.events
            .publish_from(self.session.as_ref(), event, None, payload);
    }

    /// Like `emit`, for an Event that concerns one scope.
    pub fn emit_scoped<T: Serialize>(&self, event: &str, scope: &str, payload: &T) {
        self.events
            .publish_from(self.session.as_ref(), event, Some(scope), payload);
    }

    /// Sends a `progress` notification for this request.
    pub fn progress(&self, progress: Progress) {
        let mut params = match serde_json::to_value(&progress) {
            Ok(Value::Object(map)) => map,
            _ => Map::new(),
        };
        params.insert("id".into(), self.id.clone());
        // Progress is advisory: a full queue drops it.
        let Some(session) = &self.session else { return };
        let _ = session.tx
            .try_send(framing::encode(&protocol::notification(
                METHOD_PROGRESS,
                Some(Value::Object(params)),
            )));
    }

    pub fn is_cancelled(&self) -> bool {
        self.cancel.is_cancelled()
    }
}

async fn reply(tx: &mpsc::Sender<String>, message: &Value) {
    let _ = tx.send(framing::encode(message)).await;
}

async fn refuse(tx: &mpsc::Sender<String>, id: &Value, code: i64, message: &str) {
    reply(
        tx,
        &protocol::error_response(id, &RpcError::new(code, message)),
    )
    .await;
}

/// Serves one session until the reader ends.
pub async fn serve<H, R, W>(handler: Arc<H>, reader: R, mut writer: W, config: &ServerConfig)
where
    H: Handler,
    R: AsyncRead + Unpin,
    W: AsyncWrite + Unpin + Send + 'static,
{
    static SESSIONS: AtomicU64 = AtomicU64::new(1);
    let session_id = SESSIONS.fetch_add(1, Ordering::Relaxed);
    let (tx, mut rx) = mpsc::channel::<String>(QUEUE);
    let writer_task = tokio::spawn(async move {
        while let Some(line) = rx.recv().await {
            if writer.write_all(line.as_bytes()).await.is_err() || writer.flush().await.is_err() {
                break;
            }
        }
        let _ = writer.shutdown().await;
    });
    let session = CancellationToken::new();
    let running: Arc<Mutex<HashMap<String, CancellationToken>>> = Arc::default();
    let mut client: Option<PeerInfo> = None;
    let mut lines = framing::lines(reader);
    let watching = || Session {
        id: session_id,
        access: config.event_access.clone(),
        tx: tx.clone(),
        closing: session.clone(),
    };

    loop {
        let line = tokio::select! {
            line = lines.next() => line,
            () = session.cancelled() => None,
        };
        let Some(Ok(line)) = line else { break };
        if line.trim().is_empty() {
            continue;
        }
        let message = match framing::parse(&line) {
            Parsed::ParseError => {
                refuse(&tx, &Value::Null, error::PARSE_ERROR, "parse error").await;
                continue;
            }
            Parsed::Invalid => {
                refuse(&tx, &Value::Null, error::INVALID_REQUEST, "invalid request").await;
                continue;
            }
            Parsed::Object(message) => message,
        };
        let Some(method) = message
            .get("method")
            .and_then(Value::as_str)
            .map(str::to_owned)
        else {
            continue;
        };
        let params = match message.get("params") {
            Some(Value::Object(_)) => message["params"].clone(),
            _ => json!({}),
        };
        let id = match message.get("id") {
            Some(id) if !id.is_null() => Some(id.clone()),
            _ => None,
        };

        if method == METHOD_CANCEL {
            if let Some(target) = params.get("id") {
                if let Some(token) = running.lock().unwrap().get(&target.to_string()) {
                    token.cancel();
                }
            }
            continue;
        }
        let Some(id) = id else { continue }; // notifications (including `initialized`) need no answer
        if method == METHOD_INITIALIZED {
            continue;
        }
        if method == METHOD_INITIALIZE {
            let parsed: Result<InitializeParams, _> = serde_json::from_value(params);
            let authorized = match (&config.token, &parsed) {
                (None, _) => true,
                (Some(expected), Ok(init)) => init.token.as_deref() == Some(expected.as_str()),
                (Some(_), Err(_)) => false,
            };
            if !authorized {
                refuse(&tx, &id, error::UNAUTHORIZED, "unauthorized").await;
                break; // the server closes the session after answering
            }
            let Ok(init) = parsed else {
                refuse(&tx, &id, error::INVALID_PARAMS, "invalid params").await;
                continue;
            };
            if init.protocol_version != PROTOCOL_VERSION {
                let message = format!("daemon speaks protocol {PROTOCOL_VERSION}");
                refuse(&tx, &id, error::PROTOCOL_MISMATCH, &message).await;
                break;
            }
            client = Some(init.client);
            let result = InitializeResult {
                protocol_version: PROTOCOL_VERSION.to_owned(),
                daemon_version: config.daemon_version.clone(),
                capabilities: json!({ "events": true, "progress": true, "cancel": true, "resume": true }),
            };
            let result = serde_json::to_value(result).unwrap_or(Value::Null);
            reply(&tx, &protocol::response(&id, result)).await;
            continue;
        }
        let Some(peer) = client.clone() else {
            refuse(&tx, &id, error::NOT_INITIALIZED, "not initialized").await;
            continue;
        };
        if !config.agent_enabled && method.starts_with(AGENT_NAMESPACE) {
            reply(
                &tx,
                &protocol::error_response(&id, &RpcError::not_available()),
            )
            .await;
            continue;
        }
        if method == METHOD_SUBSCRIBE {
            match serde_json::from_value::<SubscribeParams>(params) {
                Ok(params) => config.events.subscribe(watching(), &id, params),
                Err(_) => refuse(&tx, &id, error::INVALID_PARAMS, "invalid params").await,
            }
            continue;
        }

        let key = id.to_string();
        let cancel = session.child_token();
        let accepted = {
            let mut running = running.lock().unwrap();
            let accepted = running.len() < config.max_in_flight;
            if accepted {
                running.insert(key.clone(), cancel.clone());
            }
            accepted
        };
        if !accepted {
            refuse(&tx, &id, error::BUSY, "too many requests in flight").await;
            continue;
        }
        let context = CallContext {
            id: id.clone(),
            cancel,
            client: peer,
            principal: None,
            session: Some(watching()),
            events: Arc::clone(&config.events),
        };
        let call = handler.call(method, params, context);
        let tx = tx.clone();
        let running = Arc::clone(&running);
        tokio::spawn(async move {
            // A handler that stops early returns `RpcError::cancelled`; one that finished says so.
            let outcome = call.await;
            running.lock().unwrap().remove(&key);
            match outcome {
                Ok(result) => reply(&tx, &protocol::response(&id, result)).await,
                Err(error) => reply(&tx, &protocol::error_response(&id, &error)).await,
            }
        });
    }

    let overflowed = session.is_cancelled();
    session.cancel(); // closing the session cancels its requests
    config.events.remove(session_id);
    drop(tx);
    if overflowed {
        writer_task.abort();
    }
    let _ = writer_task.await;
}

/// Serves one session on a transport.
pub async fn serve_duplex<H: Handler>(handler: Arc<H>, duplex: Duplex, config: &ServerConfig) {
    serve(handler, duplex.reader, duplex.writer, config).await;
}

/// Serves this process's stdin and stdout (the daemon spawned by a client). Logs belong on stderr.
pub async fn serve_stdio<H: Handler>(handler: Arc<H>, config: &ServerConfig) {
    serve_duplex(handler, crate::transport::stdio(), config).await;
}

/// Listens on a Unix socket or Windows named pipe path and serves each connection as its own session.
pub async fn serve_socket<H: Handler>(
    handler: Arc<H>,
    path: &str,
    config: Arc<ServerConfig>,
) -> std::io::Result<()> {
    let mut listener = Listener::bind(path)?;
    loop {
        let duplex = listener.accept().await?;
        let handler = Arc::clone(&handler);
        let config = Arc::clone(&config);
        tokio::spawn(async move { serve_duplex(handler, duplex, &config).await });
    }
}
