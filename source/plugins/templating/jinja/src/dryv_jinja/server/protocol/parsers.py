"""Parse untrusted HTTP/WebSocket JSON into shared typed Dryv contracts."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from typing import TypeAlias

from dryv_api.contracts.json import JsonArray, JsonField, JsonObject, JsonValue
from dryv_api.contracts.plugins.templates import (
    RenderFileRequest,
    SessionAttach,
    SessionClose,
    SessionOpenRequest,
    TemplatePut,
)

TemplateClientMessage: TypeAlias = SessionAttach | SessionClose | TemplatePut | RenderFileRequest


def _object(value: object, field: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{field} must be an object")
    for key in value:
        if not isinstance(key, str):
            raise ValueError(f"{field} keys must be strings")
    return value


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _string(value: object, field: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a string")
    return value


def parse_json_value(value: object, field: str = "value") -> JsonValue:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{field} must not contain NaN or Infinity")
        return value
    if isinstance(value, list):
        return JsonArray(
            tuple(parse_json_value(item, f"{field}[{index}]") for index, item in enumerate(value))
        )
    if isinstance(value, Mapping):
        fields: list[JsonField] = []
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{field} keys must be strings")
            fields.append(JsonField(key, parse_json_value(item, f"{field}.{key}")))
        return JsonObject(tuple(fields))
    raise ValueError(f"{field} must contain JSON-compatible values")


def parse_json_object(value: object, field: str = "value") -> JsonObject:
    parsed = parse_json_value(value, field)
    if not isinstance(parsed, JsonObject):
        raise ValueError(f"{field} must be an object")
    return parsed


def _decode(raw: str, field: str) -> Mapping[str, object]:
    try:
        value: object = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{field} must be valid JSON") from exc
    return _object(value, field)


def parse_session_open_request_text(raw: str) -> SessionOpenRequest:
    data = _decode(raw, "session request")
    return SessionOpenRequest(client_id=_text(data.get("clientId"), "clientId"))


def parse_template_client_message_text(raw: str) -> TemplateClientMessage:
    data = _decode(raw, "template protocol message")
    message_type = _text(data.get("type"), "type")

    if message_type == "session.attach":
        return SessionAttach(
            client_id=_text(data.get("clientId"), "clientId"),
            session_id=_text(data.get("sessionId"), "sessionId"),
        )
    if message_type == "session.close":
        return SessionClose(
            client_id=_text(data.get("clientId"), "clientId"),
            session_id=_text(data.get("sessionId"), "sessionId"),
        )
    if message_type == "template.put":
        return TemplatePut(
            template_id=_text(data.get("templateId"), "templateId"),
            content=_string(data.get("content"), "content"),
        )
    if message_type == "render.file":
        return RenderFileRequest(
            file_id=_text(data.get("fileId"), "fileId"),
            template_id=_text(data.get("templateId"), "templateId"),
            context=parse_json_object(data.get("context"), "context"),
            configuration=parse_json_object(data.get("configuration", {}), "configuration"),
        )
    raise ValueError(f"unsupported template protocol message type: {message_type!r}")
