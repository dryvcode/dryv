"""Shared runtime for Dryv-generated JSON-RPC servers."""

from dryv_jsonrpc_runtime.errors import Json, RpcError, declared_failure
from dryv_jsonrpc_runtime.server import (
    CallContext,
    EventHub,
    Handler,
    ServerConfig,
    serve,
    serve_stdio,
)

__all__ = [
    "CallContext",
    "EventHub",
    "Handler",
    "Json",
    "RpcError",
    "ServerConfig",
    "declared_failure",
    "serve",
    "serve_stdio",
]
