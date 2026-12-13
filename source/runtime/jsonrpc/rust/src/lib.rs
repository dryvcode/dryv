//! Runtime for Dryv-generated JSON-RPC servers and clients.
//!
//! Implements the protocol in dryv `docs/documentation/reference/protocols/rpc.md` (version "1"): newline-delimited
//! JSON framing, request correlation, `event` and `progress` notifications, `cancel`, the
//! `initialize` / `initialized` handshake, error mapping and stdio / local-socket transports.

pub mod client;
pub mod error;
pub mod framing;
pub mod hub;
pub mod protocol;
pub mod server;
pub mod testing;
pub mod transport;

pub use client::{CallOptions, ClientConfig, RpcClient, Subscription};
pub use error::{ErrorData, RpcError, RpcResult};
pub use hub::EventHub;
pub use protocol::{InitializeParams, InitializeResult, PeerInfo, Progress, PROTOCOL_VERSION};
pub use server::{CallContext, Handler, ServerConfig};
pub use tokio_util::sync::CancellationToken;
