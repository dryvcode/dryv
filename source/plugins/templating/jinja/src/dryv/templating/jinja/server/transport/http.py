"""HTTP discovery and session-creation endpoints."""

from __future__ import annotations

from aiohttp import web
from dryv.api.contracts.plugins.templates import (
    TEMPLATE_PROTOCOL_VERSION,
    ServerInfo,
    ServerKind,
    SessionOpenResponse,
)

from dryv.templating.jinja import __version__
from dryv.templating.jinja.server.protocol import (
    encode_server_info,
    encode_session_open_response,
    parse_session_open_request_text,
)
from dryv.templating.jinja.server.sessions import SessionStore

_CAPABILITIES = (
    "template.upload",
    "render.file",
    "stream.output",
    "session.state",
    "analysis.v1alpha1",
    "render.snapshot.strict",
    "render.hermetic",
)


def create_http_routes(store: SessionStore) -> web.RouteTableDef:
    routes = web.RouteTableDef()

    @routes.get("/")
    async def server_info(request: web.Request) -> web.Response:
        websocket_scheme = "wss" if request.scheme == "https" else "ws"
        info = ServerInfo(
            kind=ServerKind.TEMPLATE_SERVER,
            name="jinja",
            version=__version__,
            protocol_version=TEMPLATE_PROTOCOL_VERSION,
            ready=True,
            websocket_url=f"{websocket_scheme}://{request.host}/ws",
            session_url=f"{request.scheme}://{request.host}/sessions",
            capabilities=_CAPABILITIES,
        )
        return web.Response(text=encode_server_info(info), content_type="application/json")

    @routes.post("/sessions")
    async def open_session(request: web.Request) -> web.Response:
        try:
            opened = parse_session_open_request_text(await request.text())
        except ValueError as exc:
            raise web.HTTPBadRequest(reason=str(exc)) from exc

        session = store.create(opened.client_id)
        response = SessionOpenResponse(session_id=session.session_id)
        return web.Response(
            text=encode_session_open_response(response),
            content_type="application/json",
            status=201,
        )

    return routes
