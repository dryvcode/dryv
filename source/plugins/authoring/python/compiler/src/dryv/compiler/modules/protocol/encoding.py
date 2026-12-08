from __future__ import annotations

import json

from dryv.compiler.contracts.json import JsonValue
from dryv.compiler.contracts.protocol import (
    AuthoringServerMessage,
    BatchMessage,
    BeginMessage,
    CancelledMessage,
    CanonicalRecord,
    DiagnosticMessage,
    EndMessage,
    ErrorMessage,
    ProtocolSourceLocation,
    ProviderHello,
)


def _source(location: ProtocolSourceLocation | None) -> dict[str, JsonValue] | None:
    if location is None:
        return None
    source_value: dict[str, JsonValue] = {"path": location.path}
    if location.line is not None:
        source_value["line"] = location.line
    if location.column is not None:
        source_value["column"] = location.column
    return source_value


def _record(record: CanonicalRecord, *, include_source: bool = True) -> dict[str, JsonValue]:
    record_value: dict[str, JsonValue] = {
        "kind": record.kind.value,
        "value": record.value,
    }
    if record.name is not None:
        record_value["name"] = record.name
    if include_source:
        source = _source(record.source)
        if source is not None:
            record_value["source"] = source
    return record_value


def _message(message: AuthoringServerMessage) -> dict[str, JsonValue]:
    if isinstance(message, ProviderHello):
        return {
            "type": "provider-hello",
            "compiler_id": message.compiler_id,
            "compiler_version": message.compiler_version,
            "author_version": message.author_version,
            "author_compatibility": message.author_compatibility,
            "author_representation": message.author_representation,
            "protocol_versions": list(message.protocol_versions),
            "runtime_ir_versions": list(message.runtime_ir_versions),
        }
    if isinstance(message, BeginMessage):
        return {
            "type": "begin",
            "session_id": message.session_id,
            "protocol_version": message.protocol_version,
            "runtime_ir_version": message.runtime_ir_version,
            "document_key": message.document_key,
            "author_version": message.author_version,
            "compiler_version": message.compiler_version,
            "author_representation": message.author_representation,
            "source": _source(message.source),
        }
    if isinstance(message, BatchMessage):
        return {
            "type": "batch",
            "session_id": message.session_id,
            "seq": message.seq,
            "items": [_record(record) for record in message.records],
        }
    if isinstance(message, DiagnosticMessage):
        diagnostic_value: dict[str, JsonValue] = {
            "type": "diagnostic",
            "session_id": message.session_id,
            "severity": message.severity.value,
            "code": message.code,
            "message": message.message,
        }
        source = _source(message.source)
        if source is not None:
            diagnostic_value["source"] = source
        return diagnostic_value
    if isinstance(message, EndMessage):
        return {
            "type": "end",
            "session_id": message.session_id,
            "seq": message.seq,
            "item_count": message.item_count,
            "digest": message.digest,
        }
    if isinstance(message, ErrorMessage):
        error_value: dict[str, JsonValue] = {
            "type": "error",
            "session_id": message.session_id,
            "code": message.code,
            "message": message.message,
        }
        source = _source(message.source)
        if source is not None:
            error_value["source"] = source
        return error_value
    if isinstance(message, CancelledMessage):
        return {
            "type": "cancelled",
            "session_id": message.session_id,
            "message": message.message,
        }
    raise TypeError(f"unsupported authoring protocol message: {type(message).__name__}")


def encode_message(message: AuthoringServerMessage) -> str:
    return json.dumps(_message(message), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def encode_record_for_digest(record: CanonicalRecord) -> bytes:
    """Encode semantic record content only; provenance must not change the semantic digest."""

    return json.dumps(
        _record(record, include_source=False),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
