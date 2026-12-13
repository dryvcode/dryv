# Rust JSON-RPC client pack

Generates a typed async Rust client for a daemon that speaks the Dryv JSON-RPC protocol (dryv `docs/documentation/reference/protocols/rpc.md`). It selects Operations with `facet: rpc` and depends on the shared runtime crate `dryv-jsonrpc-runtime` (`source/runtime/jsonrpc/rust` in this repository).

| IR                                     | Generated                                                                                   |
| -------------------------------------- | ------------------------------------------------------------------------------------------- |
| schema, enum                           | `src/models/*`: serde structs and enums                                                      |
| `rpc` Operations                       | `src/client.rs`: params structs and `Client` with `operation(params)` and `operation_with(params, CallOptions)` |
| Failure                                | `src/failures/mod.rs`: `DeclaredFailure::from_rpc_error(&error)` with typed payloads          |
| emitted Events (`operation.emissions`) | `src/events.rs` (name constant and payload type) and `Client::on_<event>(handler)` subscriptions |

```rust
let client = Client::spawn("dryvd", &["--stdio".into()], ClientConfig { token: Some(token), ..Default::default() }).await?;
let user = client.get_user_profile(GetUserProfileParams { id: "u1".into() }).await?;
let _sub = client.on_user_created(|user| println!("{}", user.display_name));
match client.ping().await { Err(e) if DeclaredFailure::from_rpc_error(&e).is_some() => {}, _ => {} }
```

`Client::connect(path, config)` connects to a Unix socket or a Windows named pipe. `CallOptions` carries a cancellation token, a timeout and a progress callback. Errors are the runtime's `RpcError` (`code`, `message`, `data.failure`, `data.payload`).

Inputs: `crate_name` (default `dryv_rpc_client`) and `runtime_dependency`, the TOML value for the runtime dependency (default `"0.1"`; the crate is not published yet, so use `{ path = "..." }`).

**Test:** `bun scripts/test-pack.ts unit/clients/rust-jsonrpc-client` generates the fixture, runs `cargo clippy --all-targets -D warnings` and `cargo test`: the exact request lines on the wire against a scripted daemon, and calls, failures, events and `agent.*` against the runtime's fixture daemon over stdio and a local socket.
