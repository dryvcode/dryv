# Rust MCP server

Generates an MCP server over newline-delimited JSON. Set the `operations` input to the rpc methods agents may call; only those are exposed, and an unknown method stops the build. `serve()` takes an initialized daemon connection, a reader and a writer. A schema input is described by its fields; nested values are left open and validated by the daemon. An operation returning one record also declares an `outputSchema`, and its result arrives as `structuredContent` as well as text.

## Cargo workspaces

Set `workspace_dependencies: true` when the generated crate is a workspace member. It then takes `dryv-jsonrpc-runtime` from the root `Cargo.toml`, so no dependency strings or relative paths are needed in `dryv.yaml`:

```toml
[workspace.dependencies]
dryv-jsonrpc-runtime = { path = "vendor/dryv/source/runtime/jsonrpc/rust" }
```
