from __future__ import annotations

import hashlib
import traceback
from collections.abc import Callable, Sequence
from pathlib import Path
from threading import Event

from dryv.compiler.compatibility import AuthorCompatibilityError, validate_author_details
from dryv.compiler.contracts.protocol import (
    AuthoringServerMessage,
    BatchMessage,
    BeginMessage,
    CancelledMessage,
    CompileRequest,
    DiagnosticMessage,
    DiagnosticSeverity,
    EndMessage,
    ErrorMessage,
    ProtocolSourceLocation,
    ProviderHello,
)
from dryv.compiler.modules.execution import (
    EnvironmentStatus,
    ProjectPythonError,
    capture_author_entrypoint,
    inspect_python_environment,
)
from dryv.compiler.modules.lowering import AuthoringValidationError, compile_document
from dryv.compiler.version import (
    AUTHOR_COMPATIBILITY,
    COMPILER_VERSION,
    SUPPORTED_AUTHORING_PROTOCOLS,
    SUPPORTED_RUNTIME_IR_VERSIONS,
)

from .encoding import encode_record_for_digest
from .records import records_from_document

MessageSink = Callable[[AuthoringServerMessage], None]


class CancellationToken:
    __slots__ = ("_event",)

    def __init__(self) -> None:
        self._event = Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()


def _select_version(
    requested: Sequence[str],
    supported: Sequence[str],
    family: str,
) -> str:
    for version in requested:
        if version in supported:
            return version
    raise ValueError(
        f"no compatible {family}; requested {tuple(requested)!r}, supported {tuple(supported)!r}"
    )


def _source_from_exception(exc: Exception, fallback: str) -> ProtocolSourceLocation:
    resolved_fallback = str(Path(fallback).expanduser().resolve())
    frames = traceback.extract_tb(exc.__traceback__)
    for frame in reversed(frames):
        if str(Path(frame.filename).resolve()) == resolved_fallback:
            return ProtocolSourceLocation(path=resolved_fallback, line=frame.lineno)
    if frames:
        frame = frames[-1]
        return ProtocolSourceLocation(path=frame.filename, line=frame.lineno)
    return ProtocolSourceLocation(path=resolved_fallback)


def _cancelled(request: CompileRequest, emit: MessageSink, token: CancellationToken) -> bool:
    if not token.cancelled:
        return False
    emit(CancelledMessage(session_id=request.session_id))
    return True


def _emit_failure(
    request: CompileRequest,
    emit: MessageSink,
    *,
    code: str,
    message: str,
    source: ProtocolSourceLocation | None,
) -> None:
    emit(
        DiagnosticMessage(
            session_id=request.session_id,
            severity=DiagnosticSeverity.ERROR,
            code=code,
            message=message,
            source=source,
        )
    )
    emit(ErrorMessage(session_id=request.session_id, code=code, message=message, source=source))


def stream_compile(
    request: CompileRequest,
    emit: MessageSink,
    *,
    cancellation: CancellationToken | None = None,
) -> bool:
    token = cancellation or CancellationToken()

    try:
        environment = inspect_python_environment(request.entrypoint)
        emit(
            ProviderHello(
                compiler_id="dryv.python",
                compiler_version=COMPILER_VERSION,
                author_version=environment.author_version or "unknown",
                author_compatibility=AUTHOR_COMPATIBILITY,
                author_representation=environment.author_representation or "unknown",
                protocol_versions=SUPPORTED_AUTHORING_PROTOCOLS,
                runtime_ir_versions=SUPPORTED_RUNTIME_IR_VERSIONS,
            )
        )
        if _cancelled(request, emit, token):
            return False
        if environment.status is not EnvironmentStatus.READY:
            _emit_failure(
                request,
                emit,
                code=environment.status.value,
                message=environment.message or "Python authoring environment is not ready",
                source=ProtocolSourceLocation(path=environment.entrypoint),
            )
            return False

        protocol_version = _select_version(
            request.protocol_versions,
            SUPPORTED_AUTHORING_PROTOCOLS,
            "Dryv Authoring Protocol version",
        )
        runtime_ir_version = _select_version(
            request.runtime_ir_versions,
            SUPPORTED_RUNTIME_IR_VERSIONS,
            "Runtime IR version",
        )

        captured = capture_author_entrypoint(
            request.entrypoint,
            python_executable=environment.python_executable,
        )
        validate_author_details(captured.author_version, captured.author_representation)
        if _cancelled(request, emit, token):
            return False
        document = compile_document(captured.state)
        if document["version"] != runtime_ir_version:
            raise ValueError(
                f"compiler emitted Runtime IR {document['version']!r}, "
                f"negotiated {runtime_ir_version!r}"
            )
        document_key = str(document["key"])
        if _cancelled(request, emit, token):
            return False

        resolved_entrypoint = str(Path(request.entrypoint).expanduser().resolve())
        records = records_from_document(
            document,
            source_path=resolved_entrypoint,
            state=captured.state,
        )
        emit(
            BeginMessage(
                session_id=request.session_id,
                protocol_version=protocol_version,
                runtime_ir_version=runtime_ir_version,
                document_key=document_key,
                author_version=captured.author_version,
                compiler_version=COMPILER_VERSION,
                author_representation=captured.author_representation,
                source=ProtocolSourceLocation(path=resolved_entrypoint),
            )
        )

        digest = hashlib.sha256()
        digest.update(runtime_ir_version.encode("utf-8"))
        digest.update(b"\n")
        digest.update(document_key.encode("utf-8"))
        digest.update(b"\n")

        seq = 0
        for offset in range(0, len(records), request.batch_size):
            if _cancelled(request, emit, token):
                return False
            batch = records[offset : offset + request.batch_size]
            for record in batch:
                digest.update(encode_record_for_digest(record))
                digest.update(b"\n")
            seq += 1
            emit(BatchMessage(session_id=request.session_id, seq=seq, records=batch))

        emit(
            EndMessage(
                session_id=request.session_id,
                seq=seq + 1,
                item_count=len(records),
                digest=f"sha256:{digest.hexdigest()}",
            )
        )
        return True
    except (
        AuthorCompatibilityError,
        AuthoringValidationError,
        ProjectPythonError,
        ValueError,
    ) as exc:
        _emit_failure(
            request,
            emit,
            code=type(exc).__name__,
            message=str(exc),
            source=_source_from_exception(exc, request.entrypoint),
        )
        return False
    except Exception as exc:
        _emit_failure(
            request,
            emit,
            code="PYTHON_AUTHORING_EXECUTION_ERROR",
            message=str(exc) or type(exc).__name__,
            source=_source_from_exception(exc, request.entrypoint),
        )
        return False
