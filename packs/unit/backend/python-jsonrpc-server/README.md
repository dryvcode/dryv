# Python JSON-RPC Server

Generates the `dryv_rpc_server` package for the [rpc facet](../../../../docs/documentation/reference/protocols/rpc.md): a `Protocol` per group, params models, a `Dispatcher`, declared Failures and typed Events. It runs on [dryv-jsonrpc-runtime](../../../../source/runtime/jsonrpc/python/README.md) and takes its types from `unit/types/python`.

Implement one service per group, then serve them:

```python
await serve_stdio(Dispatcher(users=UsersService(), jobs=JobsService()), ServerConfig(daemon_version="0.1.0"))
```

| Input           | Default           | Meaning                                     |
| --------------- | ----------------- | ------------------------------------------- |
| `package_name`  | `dryv-rpc-server` | Distribution name; the import name is fixed |
| `types_package` | `dryv-types`      | Distribution name of the types package      |
