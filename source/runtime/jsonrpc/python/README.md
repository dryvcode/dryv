# dryv-jsonrpc-runtime (Python)

The shared server runtime for Dryv-generated Python JSON-RPC servers (`unit/backend/python-jsonrpc-server`). It implements the [protocol](../../../../docs/documentation/reference/protocols/rpc.md) version `"1"` on asyncio, with no dependencies. There is no client.

```python
await serve_stdio(handler, ServerConfig(daemon_version="0.1.0"))
```

Develop: `uv run python -m pytest && uv run python -m mypy`. The tests run every shared transcript in `../transcripts`.
