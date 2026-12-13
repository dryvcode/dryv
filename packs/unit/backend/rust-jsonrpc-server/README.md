# Rust JSON-RPC server pack

Generates the daemon side of a JSON-RPC contract for Rust. It selects Operations with `facet: rpc` and depends on the shared runtime crate `dryv-jsonrpc-runtime` (`source/runtime/jsonrpc/rust` in this repository), which owns framing, the handshake, cancellation, events, progress and the stdio and local-socket transports. The wire protocol is dryv `docs/documentation/reference/protocols/rpc.md`.

| IR                                     | Generated                                                                                                                                               |
| -------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| schema, enum                           | Nothing here: bound from the [Rust types pack](../../types/rust/README.md)                                                                              |
| `rpc` Operations, per group            | `src/services/<group>_service.rs`: a `<Group>Service` trait (one `async`-style method per Operation) and the params structs                             |
| all `rpc` Operations                   | `src/dispatcher.rs`: `Dispatcher<S>` implementing the runtime's `Handler`, routing by method name; unknown methods answer `-32601`, bad params `-32602` |
| Failure                                | `src/failures/mod.rs`: `DeclaredFailure`, with `Into<RpcError>` giving code 1000, `data.failure` and `data.payload`                                     |
| emitted Events (`operation.emissions`) | `src/events.rs`: `EmitEvents`, implemented for `CallContext`, one `emit_<event>(&payload)` per emitted Event                                            |
| -                                      | `Cargo.toml`, `src/lib.rs`                                                                                                                              |

```rust
struct Service;
impl CoreService for Service {
    async fn get_user_profile(&self, params: GetUserProfileParams, _context: CallContext) -> RpcResult<CoreUserProfile> {
        // return Err(DeclaredFailure::CoreUserNotFound(..).into()) for a declared Failure
    }
    async fn touch_user(&self, params: TouchUserParams, context: CallContext) -> RpcResult<()> {
        context.emit_user_created(&profile);   // the `event` notification, before the response
        Ok(())
    }
}
let handler = Arc::new(Dispatcher::new(Service));
serve_stdio(handler, &ServerConfig { daemon_version: "0.1.0".into(), token: Some(token) }).await;
// or: serve_socket(handler, "/run/user/1000/dryvd.sock", Arc::new(config)).await
```

`CallContext` also has `progress(..)` and a `cancel` token to honour `cancel` requests. The session answers `1004` before `initialize`, `1003` for a wrong token and `1002` for `agent.*`. Params keys are the Operation input field names as written; method names come from the contract.

**Needs:** `schema.types` and `property.enum.types`, bound to the Rust types pack. Set `types_crate` to its crate name and `types_dependency` to the Cargo dependency value.

Inputs: `crate_name` (default `dryv_rpc_server`) and `runtime_dependency`, the TOML value for the runtime dependency (default `"0.1"`; the crate is not published yet, so use `{ path = "..." }`).

**Test:** `bun source/sdk/checks/rpc-packs.ts` generates the types, server and client packs with the CLI, builds them and has the client call the server.

## Cargo workspaces

Set `workspace_dependencies: true` when the generated crate is a workspace member. It then takes `dryv-jsonrpc-runtime` and your types crate from the root `Cargo.toml`, so no dependency strings or relative paths are needed in `dryv.yaml`:

```toml
[workspace.dependencies]
dryv-jsonrpc-runtime = { path = "vendor/dryv/source/runtime/jsonrpc/rust" }
my-types = { path = "crates/types" }
```
