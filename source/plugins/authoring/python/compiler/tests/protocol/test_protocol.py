from __future__ import annotations

import json
from pathlib import Path

import pytest

from dryv.compiler.modules.protocol import (
    AuthoringServerMessage,
    BatchMessage,
    BeginMessage,
    CancellationToken,
    CancelledMessage,
    CanonicalRecord,
    CanonicalRecordKind,
    CompileRequest,
    EndMessage,
    ErrorMessage,
    ProviderHello,
    encode_message,
    parse_client_message_text,
    stream_compile,
)


def _entrypoint(tmp_path: Path) -> Path:
    path = tmp_path / "author.py"
    path.write_text(
        "from dryv.author import dryv\n"
        "users = dryv.group('users')\n"
        "Email = users.property('email', dryv.Property.string.email())\n"
        "@users.schema('User')\n"
        "class User(dryv.Schema):\n"
        "    email = dryv.Field(Email)\n"
        "users.operation('GetUser', dryv.Operation(output=User))\n"
        "app = dryv.app('users').groups(users)\n",
        encoding="utf-8",
    )
    return path


def _compile_messages(entrypoint: Path, batch_size: int) -> list[AuthoringServerMessage]:
    messages: list[AuthoringServerMessage] = []
    request = CompileRequest(
        session_id="session-1",
        entrypoint=str(entrypoint),
        protocol_versions=("dryv.authoring/v1alpha1",),
        runtime_ir_versions=("dryv.ir/v1alpha1",),
        batch_size=batch_size,
    )
    assert stream_compile(request, messages.append) is True
    return messages


def _records(messages: list[AuthoringServerMessage]) -> list[CanonicalRecord]:
    return [
        record
        for message in messages
        if isinstance(message, BatchMessage)
        for record in message.records
    ]


def test_protocol_parser_uses_canonical_request_names() -> None:
    message = parse_client_message_text(
        json.dumps(
            {
                "type": "compile-request",
                "session_id": "session-1",
                "entrypoint": "./author.py",
                "protocol_versions": ["dryv.authoring/v1alpha1"],
                "runtime_ir_versions": ["dryv.ir/v1alpha1"],
                "batch_size": 32,
            }
        )
    )
    assert isinstance(message, CompileRequest)
    assert message.batch_size == 32

    with pytest.raises(ValueError, match="unsupported fields"):
        parse_client_message_text(
            json.dumps(
                {
                    "type": "compile-request",
                    "session_id": "s",
                    "entrypoint": "./author.py",
                    "protocol_versions": ["dryv.authoring/v1alpha1"],
                    "runtime_ir_versions": ["dryv.ir/v1alpha1"],
                    "sessionId": "legacy",
                }
            )
        )


def test_streams_hello_begin_batches_and_end(tmp_path: Path) -> None:
    messages = _compile_messages(_entrypoint(tmp_path), batch_size=2)
    assert isinstance(messages[0], ProviderHello)
    assert any(isinstance(message, BeginMessage) for message in messages)
    assert any(isinstance(message, BatchMessage) for message in messages)
    assert isinstance(messages[-1], EndMessage)


def test_stream_emits_canonical_property_record_kind(tmp_path: Path) -> None:
    records = _records(_compile_messages(_entrypoint(tmp_path), batch_size=128))
    email = next(record for record in records if record.name == "users.email")
    assert email.kind is CanonicalRecordKind.PRIMITIVE_PROPERTY
    assert email.kind.value == "property-primitive"


def test_batch_size_does_not_change_digest(tmp_path: Path) -> None:
    entrypoint = _entrypoint(tmp_path)
    small = _compile_messages(entrypoint, batch_size=1)[-1]
    large = _compile_messages(entrypoint, batch_size=128)[-1]
    assert isinstance(small, EndMessage)
    assert isinstance(large, EndMessage)
    assert small.digest == large.digest
    assert small.item_count == large.item_count


def test_incompatible_protocol_returns_typed_error(tmp_path: Path) -> None:
    request = CompileRequest(
        session_id="session-bad",
        entrypoint=str(_entrypoint(tmp_path)),
        protocol_versions=("dryv.authoring/v999",),
        runtime_ir_versions=("dryv.ir/v1alpha1",),
    )
    messages: list[AuthoringServerMessage] = []
    assert stream_compile(request, messages.append) is False
    assert isinstance(messages[0], ProviderHello)
    assert isinstance(messages[-1], ErrorMessage)


def test_precancelled_session_emits_cancelled(tmp_path: Path) -> None:
    request = CompileRequest(
        session_id="session-cancel",
        entrypoint=str(_entrypoint(tmp_path)),
        protocol_versions=("dryv.authoring/v1alpha1",),
        runtime_ir_versions=("dryv.ir/v1alpha1",),
    )
    token = CancellationToken()
    token.cancel()
    messages: list[AuthoringServerMessage] = []
    assert stream_compile(request, messages.append, cancellation=token) is False
    assert isinstance(messages[-1], CancelledMessage)


def test_protocol_encoder_emits_canonical_hello_keys(tmp_path: Path) -> None:
    line = encode_message(_compile_messages(_entrypoint(tmp_path), batch_size=128)[0])
    parsed = json.loads(line)
    assert parsed["type"] == "provider-hello"
    assert "compiler_id" in parsed
    assert "compilerId" not in parsed
    assert " " not in line
