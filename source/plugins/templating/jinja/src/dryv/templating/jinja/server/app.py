"""Assemble the runnable Jinja template-server application."""

from __future__ import annotations

import os

from aiohttp import web

from dryv.templating.jinja.rendering import JinjaRenderer

from .sessions import SessionStore
from .transport import create_http_routes, create_websocket_routes
from .transport.analysis import create_analysis_routes

# aiohttp rejects request bodies over 1 MiB by default; a render request carries the projected contract, which grows
# with the schema. The limit is generous and can be set with DRYV_JINJA_MAX_REQUEST_BYTES.
DEFAULT_MAX_REQUEST_BYTES = 256 * 1024 * 1024


def max_request_bytes() -> int:
    return int(os.environ.get("DRYV_JINJA_MAX_REQUEST_BYTES", DEFAULT_MAX_REQUEST_BYTES))


def create_app() -> web.Application:
    store = SessionStore()
    renderer = JinjaRenderer()
    app = web.Application(client_max_size=max_request_bytes())
    app.add_routes(create_http_routes(store))
    app.add_routes(create_analysis_routes())
    app.add_routes(create_websocket_routes(store, renderer))
    return app
