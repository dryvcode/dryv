"""Encode typed Dryv server contracts as JSON at the network boundary."""

from __future__ import annotations

import json
from typing import TypeAlias

from dryv_api.contracts.plugins.templates import (
    FileChunk,
    FileCompleted,
    FileDiagnostic,
    FileFailed,
    FileStarted,
    ServerInfo,
    SessionAttached,
    SessionClosed,
    SessionOpenResponse,
    TemplateReady,
)

TemplateServerMessage: TypeAlias = (
    SessionAttached
    | SessionClosed
    | TemplateReady
    | FileStarted
    | FileChunk
    | FileDiagnostic
    | FileCompleted
    | FileFailed
)


def _encode(value: object) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def encode_server_info(info: ServerInfo) -> str:
    return _encode(
        {
            "kind": info.kind.value,
            "name": info.name,
            "version": info.version,
            "protocolVersion": info.protocol_version,
            "ready": info.ready,
            "websocketUrl": info.websocket_url,
            "sessionUrl": info.session_url,
            "capabilities": list(info.capabilities),
        }
    )


def encode_session_open_response(response: SessionOpenResponse) -> str:
    return _encode({"sessionId": response.session_id})


def encode_template_server_message(message: TemplateServerMessage) -> str:
    if isinstance(message, SessionAttached):
        return _encode({"type": "session.attached", "sessionId": message.session_id})
    if isinstance(message, SessionClosed):
        return _encode({"type": "session.closed", "sessionId": message.session_id})
    if isinstance(message, TemplateReady):
        return _encode({"type": "template.ready", "templateId": message.template_id})
    if isinstance(message, FileStarted):
        return _encode({"type": "file.started", "fileId": message.file_id})
    if isinstance(message, FileChunk):
        return _encode(
            {"type": "file.chunk", "fileId": message.file_id, "content": message.content}
        )
    if isinstance(message, FileDiagnostic):
        return _encode(
            {
                "type": "file.diagnostic",
                "fileId": message.file_id,
                "message": message.message,
                "code": message.code,
            }
        )
    if isinstance(message, FileCompleted):
        return _encode({"type": "file.completed", "fileId": message.file_id})
    if isinstance(message, FileFailed):
        return _encode(
            {"type": "file.failed", "fileId": message.file_id, "message": message.message}
        )
    raise TypeError(f"unsupported template server message: {type(message).__name__}")
