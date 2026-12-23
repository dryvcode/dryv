# dryv-jsonrpc-runtime (Rust)

The shared Rust runtime for Dryv-generated JSON-RPC servers (`unit/backend/rust-jsonrpc-server`) and clients (`unit/clients/rust-jsonrpc-client`). It implements the protocol in dryv `docs/documentation/reference/protocols/rpc.md` (version `"1"`) on tokio.

| Module      | What it does                                                                                                                                                                                                                                                                                                |
| ----------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `framing`   | Newline-delimited JSON lines (16 MiB limit), encode and parse (parse error vs invalid request).                                                                                                                                                                                                             |
| `error`     | `RpcError { code, message, data: { failure, payload } }` and the fixed codes 1000 to 1004 plus JSON-RPC's.                                                                                                                                                                                                  |
| `protocol`  | Method names (`initialize`, `initialized`, `cancel`, `event`, `progress`), handshake and progress shapes.                                                                                                                                                                                                   |
| `server`    | `Handler` (the dispatcher hook), `serve` per session, `serve_stdio`, `serve_socket`, `CallContext` (event emission, progress, cancellation token), handshake with token check (`1003`), `1004` before initialize, `1002` for `agent.*` unless the host sets `ServerConfig.agent_enabled`, `1001` on cancel. |
| `client`    | `RpcClient`: `initialize`, typed `call`, `subscribe` (drop to unsubscribe), progress callbacks, cancellation token and timeout.                                                                                                                                                                             |
| `transport` | `stdio()`, `spawn_child`, `connect` and `Listener` for a Unix socket or a Windows named pipe (the Windows code is compiled only on Windows).                                                                                                                                                                |
| `testing`   | The shared fixture contract as a handler, used with `source/runtime/jsonrpc/transcripts`.                                                                                                                                                                                                                   |

```rust
let client = RpcClient::spawn("dryvd", &["--stdio".into()], ClientConfig { token: Some(token), ..Default::default() })?;
client.initialize().await?;
let user: User = client.call("users.get", &json!({ "id": "u1" }), CallOptions::default()).await?;
```

Develop: `cargo clippy --all-targets -- -D warnings && cargo test`. The tests run every shared transcript in `source/runtime/jsonrpc/transcripts` against the Rust server, and exercise client and server over a Unix socket and over a spawned child's stdio.

## Event authorization

Client subscription filters only narrow delivery. By default all authenticated
sessions share one authority. Set `ServerConfig::event_access` to check trusted
grants before queuing each live, replayed or direct event. Use a separate config
per connection with `serve` for different principals. A shared socket config
applies the same policy to every connection. The callback runs under the log
lock, so read an in-memory grant and avoid blocking or calling the hub. Revocation
affects subsequent decisions and cannot retract already queued events.

The log retains 512 events in memory. Treat a truncated subscription, including a
future offset or a changed daemon epoch, as a signal to refresh authoritative state.
