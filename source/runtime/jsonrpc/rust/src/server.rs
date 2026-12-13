//! The daemon side: one session per connection, a dispatcher hook, event and progress emission,
//! cancellation, the handshake and error mapping.

use std::collections::HashMap;
use std::future::Future;
use std::pin::Pin;
use std::sync::{Arc, Mutex};

use futures_util::StreamExt;
use serde::Serialize;
use serde_json::{json, Map, Value};
use tokio::io::{AsyncRead, AsyncWrite, AsyncWriteExt};
use tokio::sync::mpsc;
use tokio_util::sync::CancellationToken;

use crate::error::{self, RpcError, RpcResult};
use crate::framing::{self, Parsed};
use crate::protocol::{
    self, InitializeParams, InitializeResult, Progress, AGENT_NAMESPACE, METHOD_CANCEL,
    METHOD_EVENT, METHOD_INITIALIZE, METHOD_INITIALIZED, METHOD_PROGRESS, PROTOCOL_VERSION,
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

pub struct ServerConfig {
    pub daemon_version: String,
    /// The local access token clients must present. `None` accepts any client.
    pub token: Option<String>,
}

/// Sends notifications on the session that made the call.
#[derive(Clone)]
pub struct Emitter {
    tx: mpsc::UnboundedSender<String>,
}

impl Emitter {
    fn send(&self, message: &Value) {
        let _ = self.tx.send(framing::encode(message));
    }
}

/// What a handler gets besides its params.
#[derive(Clone)]
pub struct CallContext {
    pub id: Value,
    /// Cancelled when the client sends `cancel` for this request or the session ends.
    pub cancel: CancellationToken,
    emitter: Emitter,
}

impl CallContext {
    /// Sends an `event` notification; `event` is the Event's registry name.
    pub fn emit<T: Serialize>(&self, event: &str, payload: &T) {
        let payload = serde_json::to_value(payload).unwrap_or(Value::Null);
        self.emitter.send(&protocol::notification(
            METHOD_EVENT,
            Some(json!({ "event": event, "payload": payload })),
        ));
    }

    /// Sends a `progress` notification for this request.
    pub fn progress(&self, progress: Progress) {
        let mut params = match serde_json::to_value(&progress) {
            Ok(Value::Object(map)) => map,
            _ => Map::new(),
        };
        params.insert("id".into(), self.id.clone());
        self.emitter.send(&protocol::notification(
            METHOD_PROGRESS,
            Some(Value::Object(params)),
        ));
    }

    pub fn is_cancelled(&self) -> bool {
        self.cancel.is_cancelled()
    }
}

/// Serves one session until the reader ends.
pub async fn serve<H, R, W>(handler: Arc<H>, reader: R, mut writer: W, config: &ServerConfig)
where
    H: Handler,
    R: AsyncRead + Unpin,
    W: AsyncWrite + Unpin + Send + 'static,
{
    let (tx, mut rx) = mpsc::unbounded_channel::<String>();
    let writer_task = tokio::spawn(async move {
        while let Some(line) = rx.recv().await {
            if writer.write_all(line.as_bytes()).await.is_err() || writer.flush().await.is_err() {
                break;
            }
        }
        let _ = writer.shutdown().await;
    });
    let emitter = Emitter { tx };
    let session = CancellationToken::new();
    let running: Arc<Mutex<HashMap<String, CancellationToken>>> = Arc::default();
    let mut initialized = false;
    let mut lines = framing::lines(reader);

    while let Some(line) = lines.next().await {
        let Ok(line) = line else { break };
        if line.trim().is_empty() {
            continue;
        }
        let message = match framing::parse(&line) {
            Parsed::ParseError => {
                emitter.send(&protocol::error_response(
                    &Value::Null,
                    &RpcError::new(error::PARSE_ERROR, "parse error"),
                ));
                continue;
            }
            Parsed::Invalid => {
                emitter.send(&protocol::error_response(
                    &Value::Null,
                    &RpcError::new(error::INVALID_REQUEST, "invalid request"),
                ));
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
                emitter.send(&protocol::error_response(
                    &id,
                    &RpcError::new(error::UNAUTHORIZED, "unauthorized"),
                ));
                break; // the server closes the session after answering
            }
            initialized = true;
            let result = InitializeResult {
                protocol_version: PROTOCOL_VERSION.to_owned(),
                daemon_version: config.daemon_version.clone(),
                capabilities: json!({ "events": true, "progress": true, "cancel": true }),
            };
            emitter.send(&protocol::response(
                &id,
                serde_json::to_value(result).unwrap_or(Value::Null),
            ));
            continue;
        }
        if !initialized {
            emitter.send(&protocol::error_response(
                &id,
                &RpcError::new(error::NOT_INITIALIZED, "not initialized"),
            ));
            continue;
        }
        if method.starts_with(AGENT_NAMESPACE) {
            emitter.send(&protocol::error_response(&id, &RpcError::not_available()));
            continue;
        }

        let cancel = session.child_token();
        let key = id.to_string();
        running.lock().unwrap().insert(key.clone(), cancel.clone());
        let context = CallContext {
            id: id.clone(),
            cancel: cancel.clone(),
            emitter: emitter.clone(),
        };
        let call = handler.call(method, params, context);
        let emitter = emitter.clone();
        let running = Arc::clone(&running);
        tokio::spawn(async move {
            let outcome = call.await;
            running.lock().unwrap().remove(&key);
            let reply = if cancel.is_cancelled() {
                protocol::error_response(&id, &RpcError::cancelled())
            } else {
                match outcome {
                    Ok(result) => protocol::response(&id, result),
                    Err(error) => protocol::error_response(&id, &error),
                }
            };
            emitter.send(&reply);
        });
    }

    session.cancel(); // closing the session cancels its requests
    drop(emitter);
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
