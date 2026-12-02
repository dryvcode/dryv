"""Active typed WebSocket session with a template server."""

from __future__ import annotations

from types import TracebackType

import websockets
from websockets.asyncio.client import ClientConnection

from dryv_api.contracts.json import JsonObject
from dryv_api.contracts.plugins.templates import (
    FileChunk,
    FileCompleted,
    FileDiagnostic,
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

from .encoding import TemplateClientMessage, encode_template_client_message
from .parsers import TemplateServerMessage, parse_template_server_message_text


class TemplateProtocolError(RuntimeError):
    pass


class TemplateSession:
    def __init__(self, *, websocket_url: str, client_id: str, session_id: str) -> None:
        self.websocket_url = websocket_url
        self.client_id = client_id
        self.session_id = session_id
        self._socket: ClientConnection | None = None

    async def connect(self) -> None:
        self._socket = await websockets.connect(self.websocket_url)
        await self._send(SessionAttach(client_id=self.client_id, session_id=self.session_id))
        message = await self._receive()
        if not isinstance(message, SessionAttached):
            raise TemplateProtocolError(f"expected session.attached, got {type(message).__name__}")
        if message.session_id != self.session_id:
            raise TemplateProtocolError("session.attached returned a different sessionId")

    async def put_template(self, template_id: str, content: str) -> None:
        await self._send(TemplatePut(template_id=template_id, content=content))
        message = await self._receive()
        if not isinstance(message, TemplateReady):
            raise TemplateProtocolError(f"expected template.ready, got {type(message).__name__}")
        if message.template_id != template_id:
            raise TemplateProtocolError("template.ready returned a different templateId")

    async def render_file(
        self,
        file_id: str,
        template_id: str,
        context: JsonObject,
        configuration: JsonObject | None = None,
    ) -> str:
        request = RenderFileRequest(
            file_id=file_id,
            template_id=template_id,
            context=context,
            configuration=configuration or JsonObject(),
        )
        await self._send(request)

        chunks: list[str] = []
        while True:
            message = await self._receive()
            if (
                isinstance(
                    message,
                    (FileStarted, FileChunk, FileDiagnostic, FileCompleted, FileFailed),
                )
                and message.file_id != file_id
            ):
                raise TemplateProtocolError("received an event for a different fileId")

            if isinstance(message, FileStarted):
                continue
            if isinstance(message, FileChunk):
                chunks.append(message.content)
                continue
            if isinstance(message, FileDiagnostic):
                continue
            if isinstance(message, FileCompleted):
                return "".join(chunks)
            if isinstance(message, FileFailed):
                raise TemplateProtocolError(message.message)
            raise TemplateProtocolError(f"unexpected render event: {type(message).__name__}")

    async def close(self) -> None:
        if self._socket is None:
            return
        await self._send(SessionClose(client_id=self.client_id, session_id=self.session_id))
        message = await self._receive()
        if not isinstance(message, SessionClosed):
            raise TemplateProtocolError(f"expected session.closed, got {type(message).__name__}")
        if message.session_id != self.session_id:
            raise TemplateProtocolError("session.closed returned a different sessionId")
        await self._socket.close()
        self._socket = None

    async def _send(self, message: TemplateClientMessage) -> None:
        if self._socket is None:
            raise TemplateProtocolError("template session is not connected")
        await self._socket.send(encode_template_client_message(message))

    async def _receive(self) -> TemplateServerMessage:
        if self._socket is None:
            raise TemplateProtocolError("template session is not connected")
        raw = await self._socket.recv()
        if not isinstance(raw, str):
            raise TemplateProtocolError("template protocol messages must be text JSON")
        try:
            return parse_template_server_message_text(raw)
        except ValueError as exc:
            raise TemplateProtocolError(str(exc)) from exc

    async def __aenter__(self) -> TemplateSession:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.close()
