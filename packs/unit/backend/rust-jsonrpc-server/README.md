# Rust JSON-RPC server pack

Generates the daemon side of a JSON-RPC contract for Rust. It selects Operations with `facet: rpc` and depends on the shared runtime crate `dryv-jsonrpc-runtime` (`source/runtime/jsonrpc/rust` in this repository), which owns framing, the handshake, cancellation, events, progress and the stdio and local-socket transports. The wire protocol is dryv `docs/documentation/reference/protocols/rpc.md`.

| IR                                     | Generated                                                                                                                                               |
| -------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| schema, enum                           | Nothing here: bound from the [Rust types pack](../../types/rust/README.md)                                                                              |
| `rpc` Operations, per group            | `src/<group>/service.rs`: a `<Group>Service` trait (one `async`-style method per Operation) and the params structs                             |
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
serve_stdio(handler, &ServerConfig { daemon_version: "0.1.0".into(), token: Some(token), ..ServerConfig::default() }).await;
// or: serve_socket(handler, "/run/user/1000/dryvd.sock", Arc::new(config)).await
```

`CallContext` also has `progress(..)` and a `cancel` token to honour `cancel` requests. The session answers `1004` before `initialize`, `1003` for a wrong token and `1002` for `agent.*` by default. Hosts implementing this port set `ServerConfig.agent_enabled` to dispatch these methods after initialization. Params keys are the Operation input field names as written; method names come from the contract.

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

## One-time approval

For operations with `execution.approval`, the dispatcher requires an `ApprovalAuthority`. Its `approval_boundary` must resolve the authenticated caller and actual target from trusted application state, independently of the client's handshake or supplied arguments. It must deny if either cannot be verified. Use the same target for dispatch.

After an authorized reviewer accepts the typed command, record their decision in the same daemon's `Approvals` instance. For a `core.TouchUser` operation this looks like the following.

```rust
let reviewed = Approval::core_touch_user(caller, target, &params)?;
approvals.grant(reviewed, expires)?;
```

`expires` is a future `std::time::Instant`. The dispatcher compares the selected typed inputs and consumes the matching decision under one lock before invoking the service. A missing field, changed argument, caller or target, expired decision or concurrent second attempt is denied. Failed service calls also consume approval. The in-memory store is for one process. Outstanding decisions disappear on restart. Keep the authority and grant interface private to the trusted service. Authorization policies are still required separately.

## Shared RPC types

Enable `rpc: true` on the Rust types activation and supply `runtime_dependency` or `workspace_dependencies: true`. One failure enum carries the sender’s required payload and the receiver’s optional payload through distinct type parameters. Both transports import that enum. Domain modules own the operation methods and service traits. The client root owns connection lifecycle and subscriptions.

Generated parameter structs reject unknown keys. A misspelled input fails before the service is called, including calls from a tool adapter.

When an operation declares `execution.expiry`, `grant` rejects a deadline beyond
that many seconds from the trusted grant time. Rejection leaves a valid decision
intact. The server's production activation checks the selected RPC operations
before rendering. A database plan, retry or timeout requires another executor.

For an application with production delivery enabled, bind the optional
`operation.implementation` slot to a service pack. Provide one managed symbol
per selected operation and construct the dispatcher with that implementation.
See the `sqlite-pack` fixture for a generated delegate calling a typed service.


## Feature implementations and direct calls

The group service owns the shared signatures. Each selected feature also gets a trait under `src/<group>/features/[scope]/<feature>.rs`. When all selected operations have feature owners, construct `dispatcher::Registry` with an implementation for each feature and the required authorities. The generated group implementation delegates to these owners. `dispatcher::METHODS` lists the selected wire names.

Use `Dispatcher::call_<group>_<operation>` with `CallContext::local` for an in-process call. Wire and local entry points share cancellation, availability, identity, policy checks and approval consumption. An optional availability function distinguishes disabled and temporarily unavailable known methods. An unknown name fails with the method-not-found code.

For authenticated or policy-protected methods, implement `CallerAuthority` per session. Resolve live identity and grants each time. A peer name, a client parameter or an old principal is insufficient. Every required policy group must pass. One grant from a group of alternatives suffices. When a protected method also needs approval, the principal must match its approval boundary. The fixture in `source/sdk/tests/fixtures/projects/rpc-packs` exercises revocation and two separate owners.

For generated persistence, bind `operation.implementation` and set `executor_crate` to the enabled execution pack's crate name. The executor must share the application and authoring source and enable production for a production dispatcher. The dispatcher supplies no implicit database authorization.
