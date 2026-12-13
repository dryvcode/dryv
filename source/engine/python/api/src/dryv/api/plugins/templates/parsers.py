"""Runtime parsers from untyped wire data into typed template contracts.

This module is an I/O boundary. Raw JSON/YAML mappings are allowed only while
being validated and converted into known contract classes.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from typing import TypeAlias

from dryv.api.contracts.json import JsonArray, JsonField, JsonObject, JsonValue
from dryv.api.contracts.plugins.templates import (
    FileChunk,
    FileCompleted,
    FileDiagnostic,
    FileFailed,
    FileStarted,
    RuntimeKind,
    ServerDescriptor,
    ServerInfo,
    ServerKind,
    ServerRegistry,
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


def _object(value: object, field: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{field} must be an object")
    for key in value:
        if not isinstance(key, str):
            raise ValueError(f"{field} keys must be strings")
    return value


def _string(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _boolean(value: object, field: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{field} must be a boolean")
    return value


def _optional_string(value: object, field: str) -> str | None:
    if value is None:
        return None
    return _string(value, field)


def _string_tuple(value: object, field: str) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError(f"{field} must be an array")
    return tuple(_string(item, f"{field}[]") for item in value)


def _optional_command(value: object, field: str = "command") -> tuple[str, ...] | None:
    if value is None:
        return None
    command = _string_tuple(value, field)
    if not command:
        raise ValueError(f"{field} must contain at least one item")
    return command


def _optional_runtime(value: object) -> RuntimeKind | None:
    if value is None:
        return None
    try:
        return RuntimeKind(_string(value, "runtime"))
    except ValueError as exc:
        expected = ", ".join(kind.value for kind in RuntimeKind)
        raise ValueError(f"runtime must be one of: {expected}") from exc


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


def _server_kind(value: object, field: str = "kind") -> ServerKind:
    try:
        return ServerKind(_string(value, field))
    except ValueError as exc:
        expected = ", ".join(kind.value for kind in ServerKind)
        raise ValueError(f"{field} must be one of: {expected}") from exc


def parse_server_descriptor(value: object, *, api_version: str | None = None) -> ServerDescriptor:
    data = _object(value, "server descriptor")
    kind = _server_kind(data.get("kind"))
    return ServerDescriptor(
        api_version=api_version or _string(data.get("apiVersion"), "apiVersion"),
        kind=kind,
        name=_string(data.get("name"), "name"),
        url=_optional_string(data.get("url"), "url"),
        runtime=_optional_runtime(data.get("runtime")),
        entry=_optional_string(data.get("entry"), "entry"),
        module=_optional_string(data.get("module"), "module"),
        command=_optional_command(data.get("command")),
    )


def parse_server_registry(value: object) -> ServerRegistry:
    data = _object(value, "server registry")
    api_version = _string(data.get("apiVersion"), "apiVersion")
    if "kind" in data:
        raise ValueError("server registry must not declare kind")
    servers = data.get("servers")
    if not isinstance(servers, Sequence) or isinstance(servers, (str, bytes, bytearray)):
        raise ValueError("servers must be an array")
    return ServerRegistry(
        api_version=api_version,
        servers=tuple(parse_server_descriptor(item, api_version=api_version) for item in servers),
    )


def parse_server_document(value: object) -> ServerRegistry:
    data = _object(value, "server document")
    if "servers" not in data:
        raise ValueError("server document must declare servers")
    return parse_server_registry(value)


def parse_server_info(value: object) -> ServerInfo:
    data = _object(value, "server info")
    try:
        kind = ServerKind(_string(data.get("kind"), "kind"))
    except ValueError as exc:
        raise ValueError("runtime server kind must be TEMPLATE_SERVER") from exc
    return ServerInfo(
        kind=kind,
        name=_string(data.get("name"), "name"),
        version=_string(data.get("version"), "version"),
        protocol_version=_string(data.get("protocolVersion"), "protocolVersion"),
        ready=_boolean(data.get("ready"), "ready"),
        websocket_url=_string(data.get("websocketUrl"), "websocketUrl"),
        session_url=_string(data.get("sessionUrl"), "sessionUrl"),
        capabilities=_string_tuple(data.get("capabilities", []), "capabilities"),
    )


def parse_session_open_response(value: object) -> SessionOpenResponse:
    data = _object(value, "session response")
    return SessionOpenResponse(session_id=_string(data.get("sessionId"), "sessionId"))


def parse_template_server_message_text(raw: str) -> TemplateServerMessage:
    try:
        value: object = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("template server returned invalid JSON") from exc
    return parse_template_server_message(value)


def parse_template_server_message(value: object) -> TemplateServerMessage:
    data = _object(value, "template protocol message")
    message_type = _string(data.get("type"), "type")

    if message_type == "session.attached":
        return SessionAttached(session_id=_string(data.get("sessionId"), "sessionId"))
    if message_type == "session.closed":
        return SessionClosed(session_id=_string(data.get("sessionId"), "sessionId"))
    if message_type == "template.ready":
        return TemplateReady(template_id=_string(data.get("templateId"), "templateId"))

    file_id = _string(data.get("fileId"), "fileId")
    if message_type == "file.started":
        return FileStarted(file_id=file_id)
    if message_type == "file.chunk":
        content = data.get("content")
        if not isinstance(content, str):
            raise ValueError("content must be a string")
        return FileChunk(file_id=file_id, content=content)
    if message_type == "file.diagnostic":
        return FileDiagnostic(
            file_id=file_id,
            message=_string(data.get("message"), "message"),
            code=_optional_string(data.get("code"), "code"),
        )
    if message_type == "file.completed":
        return FileCompleted(file_id=file_id)
    if message_type == "file.failed":
        return FileFailed(
            file_id=file_id,
            message=_string(data.get("message"), "message"),
        )
    raise ValueError(f"unsupported template protocol message type: {message_type!r}")
