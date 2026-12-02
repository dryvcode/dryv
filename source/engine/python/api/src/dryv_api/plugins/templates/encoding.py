"""Encode typed template contracts at the network boundary.

Encoders return JSON text, never a free dictionary contract.
"""

from __future__ import annotations

import json
from typing import TypeAlias

from dryv_api.contracts.json import JsonArray, JsonObject, JsonValue
from dryv_api.contracts.plugins.templates import (
    RenderFileRequest,
    SessionAttach,
    SessionClose,
    SessionOpenRequest,
    TemplatePut,
)

TemplateClientMessage: TypeAlias = SessionAttach | SessionClose | TemplatePut | RenderFileRequest


def _wire_json_value(value: JsonValue) -> object:
    if isinstance(value, JsonObject):
        return {field.name: _wire_json_value(field.value) for field in value.fields}
    if isinstance(value, JsonArray):
        return [_wire_json_value(item) for item in value.items]
    return value


def _encode(value: object) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def encode_session_open_request(request: SessionOpenRequest) -> str:
    return _encode({"clientId": request.client_id})


def encode_template_client_message(message: TemplateClientMessage) -> str:
    if isinstance(message, SessionAttach):
        return _encode(
            {
                "type": "session.attach",
                "clientId": message.client_id,
                "sessionId": message.session_id,
            }
        )
    if isinstance(message, SessionClose):
        return _encode(
            {
                "type": "session.close",
                "clientId": message.client_id,
                "sessionId": message.session_id,
            }
        )
    if isinstance(message, TemplatePut):
        return _encode(
            {
                "type": "template.put",
                "templateId": message.template_id,
                "content": message.content,
            }
        )
    if isinstance(message, RenderFileRequest):
        return _encode(
            {
                "type": "render.file",
                "fileId": message.file_id,
                "templateId": message.template_id,
                "context": _wire_json_value(message.context),
                "configuration": _wire_json_value(message.configuration),
            }
        )
    raise TypeError(f"unsupported template client message: {type(message).__name__}")
