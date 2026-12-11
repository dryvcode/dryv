from __future__ import annotations

import json
from collections.abc import Mapping, Sequence

from dryv.compiler.contracts.protocol import CancelRequest, CompileRequest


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


def _strings(value: object, field: str) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError(f"{field} must be an array")
    result = tuple(_string(item, f"{field}[]") for item in value)
    if len(set(result)) != len(result):
        raise ValueError(f"{field} must not contain duplicates")
    return result


def _integer(value: object, field: str) -> int:
    if type(value) is not int:
        raise ValueError(f"{field} must be an integer")
    return value


def _reject_unknown(data: Mapping[str, object], allowed: frozenset[str], field: str) -> None:
    unknown = set(data) - allowed
    if unknown:
        raise ValueError(f"{field} contains unsupported fields: {sorted(unknown)!r}")


def parse_client_message_text(raw: str) -> CompileRequest | CancelRequest:
    try:
        value: object = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("authoring protocol message must be valid JSON") from exc
    data = _object(value, "authoring protocol message")
    message_type = _string(data.get("type"), "type")

    if message_type == "compile-request":
        _reject_unknown(
            data,
            frozenset(
                {
                    "type",
                    "session_id",
                    "entrypoint",
                    "protocol_versions",
                    "runtime_ir_versions",
                    "batch_size",
                }
            ),
            "compile request",
        )
        batch_size_value = data.get("batch_size", 64)
        return CompileRequest(
            session_id=_string(data.get("session_id"), "session_id"),
            entrypoint=_string(data.get("entrypoint"), "entrypoint"),
            protocol_versions=_strings(data.get("protocol_versions"), "protocol_versions"),
            runtime_ir_versions=_strings(data.get("runtime_ir_versions"), "runtime_ir_versions"),
            batch_size=_integer(batch_size_value, "batch_size"),
        )

    if message_type == "cancel-request":
        _reject_unknown(data, frozenset({"type", "session_id"}), "cancel request")
        return CancelRequest(session_id=_string(data.get("session_id"), "session_id"))

    raise ValueError(f"unsupported authoring protocol message type: {message_type!r}")
