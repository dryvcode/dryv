"""WebSocket transport for stateful template rendering sessions."""

from __future__ import annotations

from aiohttp import WSCloseCode, WSMsgType, web
from dryv.api.contracts.plugins.templates import (
    FileChunk,
    FileCompleted,
    FileFailed,
    FileStarted,
    RenderFileRequest,
    SessionAttach,
    SessionAttached,
    SessionClose,
    SessionClosed,
    TemplatePut,
    TemplateReady,
)
from jinja2 import TemplateError

from dryv.templating.jinja.rendering import JinjaRenderer
from dryv.templating.jinja.server.protocol import (
    encode_template_server_message,
    parse_template_client_message_text,
)
from dryv.templating.jinja.server.protocol.encoding import TemplateServerMessage
from dryv.templating.jinja.server.sessions import (
    SessionNotFoundError,
    SessionStore,
    TemplateServerSession,
)


def create_websocket_routes(store: SessionStore, renderer: JinjaRenderer) -> web.RouteTableDef:
    routes = web.RouteTableDef()

    @routes.get("/ws")
    async def template_socket(request: web.Request) -> web.WebSocketResponse:
        socket = web.WebSocketResponse()
        await socket.prepare(request)
        attached: TemplateServerSession | None = None

        async for incoming in socket:
            if incoming.type is WSMsgType.TEXT:
                try:
                    message = parse_template_client_message_text(incoming.data)
                    attached, should_close = await _handle_message(
                        socket=socket,
                        store=store,
                        renderer=renderer,
                        attached=attached,
                        message=message,
                    )
                except ValueError as exc:
                    await socket.close(code=WSCloseCode.PROTOCOL_ERROR, message=str(exc).encode())
                    break
                if should_close:
                    break
                continue

            if incoming.type is WSMsgType.BINARY:
                await socket.close(
                    code=WSCloseCode.UNSUPPORTED_DATA,
                    message=b"template protocol messages must be text JSON",
                )
                break
            if incoming.type in {WSMsgType.CLOSE, WSMsgType.CLOSED, WSMsgType.ERROR}:
                break

        return socket

    return routes


async def _handle_message(
    *,
    socket: web.WebSocketResponse,
    store: SessionStore,
    renderer: JinjaRenderer,
    attached: TemplateServerSession | None,
    message: SessionAttach | SessionClose | TemplatePut | RenderFileRequest,
) -> tuple[TemplateServerSession | None, bool]:
    if isinstance(message, SessionAttach):
        if attached is not None:
            raise ValueError("template session is already attached")
        try:
            session = store.require(message.session_id)
        except SessionNotFoundError as exc:
            raise ValueError("unknown sessionId") from exc
        if session.client_id != message.client_id:
            raise ValueError("clientId does not own this session")
        await _send(socket, SessionAttached(session_id=session.session_id))
        return session, False

    if attached is None:
        raise ValueError("session.attach must be the first WebSocket message")

    if isinstance(message, SessionClose):
        _require_owner(attached, message.client_id, message.session_id)
        store.remove(attached.session_id)
        await _send(socket, SessionClosed(session_id=attached.session_id))
        await socket.close()
        return None, True

    if isinstance(message, TemplatePut):
        attached.put_template(message)
        await _send(socket, TemplateReady(template_id=message.template_id))
        return attached, False

    if isinstance(message, RenderFileRequest):
        await _render_file(socket, attached, renderer, message)
        return attached, False

    raise ValueError(f"unsupported message: {type(message).__name__}")


async def _render_file(
    socket: web.WebSocketResponse,
    session: TemplateServerSession,
    renderer: JinjaRenderer,
    request: RenderFileRequest,
) -> None:
    try:
        template = session.template_content(request.template_id)
    except KeyError:
        await _send(
            socket,
            FileFailed(
                file_id=request.file_id,
                message=f"unknown templateId {request.template_id!r}",
            ),
        )
        return

    await _send(socket, FileStarted(file_id=request.file_id))
    try:
        for content in renderer.generate(
            template=template,
            context=request.context,
            configuration=request.configuration,
        ):
            if content:
                await _send(socket, FileChunk(file_id=request.file_id, content=content))
    except (TemplateError, ValueError, TypeError) as exc:
        message = str(exc).strip() or type(exc).__name__
        await _send(socket, FileFailed(file_id=request.file_id, message=message))
        return

    await _send(socket, FileCompleted(file_id=request.file_id))


def _require_owner(session: TemplateServerSession, client_id: str, session_id: str) -> None:
    if session.session_id != session_id:
        raise ValueError("session.close returned a different sessionId")
    if session.client_id != client_id:
        raise ValueError("clientId does not own this session")


async def _send(socket: web.WebSocketResponse, message: TemplateServerMessage) -> None:
    await socket.send_str(encode_template_server_message(message))
