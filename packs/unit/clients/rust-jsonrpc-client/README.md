# Rust JSON-RPC client pack

Generates a typed async Rust client for a daemon that speaks the Dryv JSON-RPC protocol (dryv `docs/documentation/reference/protocols/rpc.md`). It selects Operations with `facet: rpc` and depends on the shared runtime crate `dryv-jsonrpc-runtime` (`source/runtime/jsonrpc/rust` in this repository).

| IR                                     | Generated                                                                                                       |
| -------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| schema, enum                           | Nothing here: bound from the [Rust types pack](../../types/rust/README.md)                                      |
| `rpc` Operations                       | `src/client.rs`: params structs and `Client` with `operation(params)` and `operation_with(params, CallOptions)` |
| Failure                                | `src/failures/mod.rs`: `DeclaredFailure::from_rpc_error(&error)` with typed payloads                            |
| emitted Events (`operation.emissions`) | `src/events.rs` (name constant and payload type) and `Client::on_<event>(handler)` subscriptions                |

```rust
let client = Client::spawn("dryvd", &["--stdio".into()], ClientConfig { token: Some(token), ..Default::default() }).await?;
let user = client.get_user_profile(GetUserProfileParams { id: "u1".into() }).await?;
let _sub = client.on_user_created(|user| println!("{}", user.display_name));
match client.ping().await { Err(e) if DeclaredFailure::from_rpc_error(&e).is_some() => {}, _ => {} }
```

`Client::connect(path, config)` connects to a Unix socket or a Windows named pipe. `CallOptions` carries a cancellation token, a timeout and a progress callback. Errors are the runtime's `RpcError` (`code`, `message`, `data.failure`, `data.payload`).

Inputs: `crate_name` (default `dryv_rpc_client`) and `runtime_dependency`, the TOML value for the runtime dependency (default `"0.1"`; the crate is not published yet, so use `{ path = "..." }`).

**Test:** `bun source/sdk/checks/rpc-packs.ts` generates the types, server and client packs with the CLI, builds them and has the client call the server.

**Needs:** `schema.types` and `property.enum.types`, bound to the [Rust types pack](../../types/rust/README.md). Set `types_crate` and `types_dependency`.

When two groups share an Operation name, only those Operations get the group as a prefix (`jobs_status` in Rust, `jobsStatus` in TypeScript); the TypeScript index re-exports their modules as namespaces.

## Cargo workspaces

Set `workspace_dependencies: true` when the generated crate is a workspace member. It then takes `dryv-jsonrpc-runtime` and your types crate from the root `Cargo.toml`, so no dependency strings or relative paths are needed in `dryv.yaml`:

```toml
[workspace.dependencies]
dryv-jsonrpc-runtime = { path = "vendor/dryv/source/runtime/jsonrpc/rust" }
my-types = { path = "crates/types" }
```

## Shared RPC types

Enable `rpc: true` on the Rust types activation and supply `runtime_dependency` or `workspace_dependencies: true`. One failure enum carries the sender’s required payload and the receiver’s optional payload through distinct type parameters. Both transports import that enum. Domain modules own the operation methods and service traits. The client root owns connection lifecycle and subscriptions.
