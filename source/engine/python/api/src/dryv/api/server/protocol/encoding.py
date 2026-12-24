"""Encode typed Dryv API contracts at the client network boundary."""

from __future__ import annotations

import asyncio
import base64
import json
from collections.abc import Callable, Sequence
from typing import Any, cast
from uuid import uuid4

from dryv.engine.contracts.engine import (
    AuthorDeveloperResult,
    AuthorDeveloperTestResult,
    Diagnostic,
    EngineCapabilities,
    GenerationTrace,
    PackDeveloperResult,
    PackDeveloperTestResult,
    PlannedArtifact,
    PlannedArtifactTrace,
    PlannedExportMember,
    PlannedGeneratedDependency,
    PlannedPartition,
    PlannedSubject,
    PlannedSymbol,
    PlanResult,
    PrepareResult,
    SourceLocation,
    TraceReference,
    ValidationResult,
)
from dryv.engine.contracts.engine.environment import EnvironmentRequest
from pydantic import BaseModel

from dryv.api.contracts.api import (
    API_PROTOCOL_VERSION,
    ApiClientSessionInfo,
    ApiError,
    ApiGenerationEvent,
    ApiServerInfo,
    ApiTemplateServerInfo,
    ArtifactChunk,
    ArtifactCompleted,
    ArtifactStarted,
    GenerationCompleted,
    GenerationDiagnostic,
    GenerationFailed,
    GenerationStarted,
)


def _encode(value: object) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def _wire_location(location: SourceLocation | None) -> object:
    if location is None:
        return None
    return {
        "path": location.path,
        "line": location.line,
        "column": location.column,
    }


def _wire_diagnostic(diagnostic: Diagnostic) -> object:
    return {
        "severity": diagnostic.severity,
        "code": diagnostic.code,
        "message": diagnostic.message,
        "source": diagnostic.source,
        "location": _wire_location(diagnostic.location),
    }


def _wire_trace(trace: TraceReference) -> object:
    return {"kind": trace.kind, "id": trace.id, "reason": trace.reason}


def _wire_engine_capabilities(capabilities: EngineCapabilities) -> object:
    return {
        "contract_version": capabilities.contract_version,
        "engine_version": capabilities.engine_version,
        "workflows": list(capabilities.workflows),
        "operations": list(capabilities.operations),
        "documents": [
            {"family": document.family, "version": document.version}
            for document in capabilities.documents
        ],
        "workspace_file_kinds": list(capabilities.workspace_file_kinds),
        "environment_protocol_versions": list(capabilities.environment_protocol_versions),
        "authoring_protocol_versions": list(capabilities.authoring_protocol_versions),
        "runtime_ir_versions": list(capabilities.runtime_ir_versions),
    }


def _wire_template_server(server: ApiTemplateServerInfo) -> object:
    return {
        "kind": server.kind.value,
        "name": server.name,
        "version": server.version,
        "protocol_version": server.protocol_version,
        "ready": server.ready,
        "url": server.url,
        "websocket_url": server.websocket_url,
        "session_url": server.session_url,
        "capabilities": list(server.capabilities),
    }


def _wire_client_session(session: ApiClientSessionInfo | None) -> object:
    if session is None:
        return None
    return {
        "protocol_version": session.protocol_version,
        "websocket_url": session.websocket_url,
        "heartbeat_interval_seconds": session.heartbeat_interval_seconds,
        "heartbeat_timeout_seconds": session.heartbeat_timeout_seconds,
        "streams": [stream.value for stream in session.streams],
    }


def _wire_planned_subject(subject: PlannedSubject) -> object:
    return {
        "subject": subject.subject,
        "ref": subject.ref,
        "part": subject.part,
    }


def _wire_planned_partition(partition: PlannedPartition | None) -> object:
    if partition is None:
        return None
    return {
        "axis": partition.axis,
        "key": partition.key,
        "subject": partition.subject,
    }


def _wire_planned_symbol(symbol: PlannedSymbol) -> object:
    return {
        "key": symbol.key,
        "value": symbol.value,
    }


def _wire_planned_dependency(dependency: PlannedGeneratedDependency) -> object:
    return {
        "template": dependency.template,
        "consumer": _wire_planned_subject(dependency.consumer),
        "subject": _wire_planned_subject(dependency.subject),
        "path": dependency.path,
        "symbols": [_wire_planned_symbol(item) for item in dependency.symbols],
    }


def _wire_planned_export(member: PlannedExportMember) -> object:
    return {
        "template": member.template,
        "path": member.path,
        "symbols": [_wire_planned_symbol(item) for item in member.symbols],
    }


def _wire_planned_artifact_trace(trace: PlannedArtifactTrace) -> object:
    return {
        "pack_activation": trace.pack_activation,
        "pack_key": trace.pack_key,
        "template": trace.template,
        "selection": trace.selection,
        "source": trace.source,
        "output_name": trace.output_name,
        "output_path": list(trace.output_path),
        "renderer_extension": trace.renderer_extension,
    }


def _wire_planned_artifact(artifact: PlannedArtifact) -> object:
    return {
        "id": artifact.id,
        "pack": artifact.pack,
        "pack_key": artifact.pack_key,
        "template": artifact.template,
        "source": artifact.source,
        "path": artifact.path,
        "mode": artifact.mode,
        "ownership": artifact.ownership,
        "renderer": artifact.renderer,
        "partition": _wire_planned_partition(artifact.partition),
        "subjects": [_wire_planned_subject(item) for item in artifact.subjects],
        "symbols": [_wire_planned_symbol(item) for item in artifact.symbols],
        "dependencies": [_wire_planned_dependency(item) for item in artifact.dependencies],
        "exports": [_wire_planned_export(item) for item in artifact.exports],
        "trace": _wire_planned_artifact_trace(artifact.trace),
    }


def _wire_environment_value(value: object) -> object:
    if isinstance(value, bytes):
        return base64.b64encode(value).decode("ascii")
    if isinstance(value, list):
        return [_wire_environment_value(item) for item in value]
    if not isinstance(value, dict):
        return value

    encoded: dict[str, object] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            raise TypeError("environment wire object keys must be strings")
        encoded[key] = _wire_environment_value(item)

    if value.get("kind") == "binary":
        content = value.get("content")
        if not isinstance(content, bytes):
            raise TypeError("binary environment resources must contain bytes")
        encoded["content"] = base64.b64encode(content).decode("ascii")
        encoded["encoding"] = "base64"

    return encoded


def encode_server_info(info: ApiServerInfo) -> str:
    return _encode(
        {
            "kind": info.kind.value,
            "name": info.name,
            "version": info.version,
            "protocol_version": info.protocol_version,
            "url": info.url,
            "capabilities": list(info.capabilities),
            "engine": _wire_engine_capabilities(info.engine),
            "template_servers": [_wire_template_server(server) for server in info.template_servers],
            "client_session": _wire_client_session(info.client_session),
            "max_request_body_bytes": info.max_request_body_bytes,
        }
    )


def encode_api_error(error: ApiError) -> str:
    return _encode(
        {
            "code": error.code,
            "message": error.message,
            "request_id": error.request_id,
        }
    )


def encode_prepare_result(result: PrepareResult) -> str:
    payload = result.model_dump(mode="python", by_alias=True, exclude_none=True)
    return _encode(_wire_environment_value(payload))


def encode_environment_request(request: EnvironmentRequest) -> str:
    payload = request.model_dump(mode="python", by_alias=True, exclude_none=True)
    return _encode(_wire_environment_value(payload))


def encode_pack_developer_result(
    result: PackDeveloperResult | PackDeveloperTestResult,
) -> str:
    return _encode(result.model_dump(mode="json", by_alias=True, exclude_none=True))


def encode_author_developer_result(result: AuthorDeveloperResult) -> str:
    return _encode(result.model_dump(mode="json", by_alias=True, exclude_none=True))


def encode_author_developer_test_result(result: AuthorDeveloperTestResult) -> str:
    return _encode(result.model_dump(mode="json", by_alias=True, exclude_none=True))


def encode_validation_result(result: ValidationResult) -> str:
    return _encode(
        {
            "contract_version": result.contract_version,
            "request_id": result.request_id,
            "valid": result.valid,
            "diagnostics": [_wire_diagnostic(item) for item in result.diagnostics],
        }
    )


def encode_plan_result(result: PlanResult) -> str:
    return _encode(
        {
            "contract_version": result.contract_version,
            "request_id": result.request_id,
            "success": result.success,
            "artifacts": [_wire_planned_artifact(item) for item in result.artifacts],
            "deliveries": [item.model_dump(mode="json") for item in result.deliveries],
            "diagnostics": [_wire_diagnostic(item) for item in result.diagnostics],
        }
    )


def _encode_completed(event: GenerationCompleted, base: dict[str, str]) -> str:
    """The completion event. Its `trace` and `evidence.trace` are the same trace, which is most of the message
    (about 78 MB of 175 MB for 5000 artifacts), so it is dumped and encoded once and spliced in twice."""
    trace = event.trace
    evidence = event.evidence
    trace_wire = trace.model_dump(mode="json", by_alias=True) if trace is not None else None
    shared = evidence is not None and trace is not None and evidence.trace is trace
    placeholder = f"@@trace:{uuid4().hex}@@"
    payload: dict[str, object] = {
        **base,
        "type": "generation.completed",
        "trace": placeholder if shared else trace_wire,
        "evidence": (
            {
                "version": evidence.version,
                "trace": (
                    placeholder if shared else evidence.trace.model_dump(mode="json", by_alias=True)
                ),
                "artifacts": [_wire_planned_artifact(item) for item in evidence.artifacts],
            }
            if evidence is not None
            else None
        ),
        "changeAnalysis": (
            event.change_analysis.model_dump(mode="json", by_alias=True)
            if event.change_analysis is not None
            else None
        ),
        # Sent only when the project or its packs declare actions.
        **(
            {"actions": [item.model_dump(mode="json") for item in event.actions]}
            if event.actions
            else {}
        ),
    }
    text = _encode(payload)
    if not shared:
        return text
    return text.replace(json.dumps(placeholder), _encode(trace_wire))


_CHUNK_ITEMS = 100


async def _list_text(items: Sequence[object], convert: Callable[[Any], object]) -> str:
    """JSON text of a list, encoded in slices with a pause between them so the event loop keeps running."""
    pieces: list[str] = []
    for start in range(0, len(items), _CHUNK_ITEMS):
        chunk = [convert(item) for item in items[start : start + _CHUNK_ITEMS]]
        pieces.append(_encode(chunk)[1:-1])
        await asyncio.sleep(0)
    return "[" + ",".join(pieces) + "]"


def _dump_item(item: Any) -> object:
    return item.model_dump(mode="json", by_alias=True)


class _PathTable:
    """Every distinct context path of a trace once; records refer to a path by its position."""

    def __init__(self) -> None:
        self._index: dict[str, int] = {}

    def add(self, path: str) -> int:
        return self._index.setdefault(path, len(self._index))

    def paths(self) -> list[str]:
        return list(self._index)


_PATH_LIST_KEYS = ("requestedPaths", "materializedPaths", "unmaterializedPaths")


def _compact_artifact_trace(item: Any, table: _PathTable) -> object:
    """An artifact trace with its paths as positions in the table (the lists repeat the same paths per artifact)."""
    wire = cast("dict[str, Any]", _dump_item(item))
    for key in _PATH_LIST_KEYS:
        wire[key] = [table.add(path) for path in wire[key]]
    for entry in wire["context"]:
        entry["path"] = table.add(entry["path"])
    return wire


async def _trace_text(trace: GenerationTrace, *, path_table: bool = False) -> str:
    """The text `_encode(trace.model_dump(mode="json", by_alias=True))` gives, field by field.

    With `path_table` the artifact traces refer to paths by position and the trace gains a `paths` list, the
    table, after its other fields.
    """
    table = _PathTable()
    fields: list[str] = []
    for name, field in type(trace).model_fields.items():
        value = getattr(trace, name)
        key = field.serialization_alias or name
        if path_table and name == "artifacts":
            text = await _list_text(value, lambda item: _compact_artifact_trace(item, table))
        elif isinstance(value, list):
            text = await _list_text(value, _dump_item)
        elif isinstance(value, BaseModel):
            text = _encode(_dump_item(value))
        else:
            text = _encode(value)
        fields.append(f"{_encode(key)}:{text}")
    if path_table:
        fields.append(f"{_encode('paths')}:{_encode(table.paths())}")
    return "{" + ",".join(fields) + "}"


async def encode_generation_event_async(
    event: ApiGenerationEvent,
    *,
    omit_completion_trace: bool = False,
    path_table: bool = False,
) -> str:
    """`encode_generation_event`, but the large completion event is encoded in slices that yield to the loop.

    Encoding 175 MB in one call holds the interpreter for seconds, long enough for a client's ping to time out.
    The text is the same as the one `encode_generation_event` returns, unless `path_table` is set: then each
    trace carries a `paths` table and its artifact traces refer to paths by position.
    """
    if not isinstance(event, GenerationCompleted):
        return encode_generation_event(event)
    trace = event.trace
    evidence = event.evidence
    if omit_completion_trace and evidence is not None and evidence.trace is trace:
        # The client asked for the trace once: `evidence.trace` is the same trace, so top-level `trace` is null.
        trace = None
    base = {"api_version": API_PROTOCOL_VERSION, "request_id": event.request_id}
    marks = {name: f"@@{name}:{uuid4().hex}@@" for name in ("trace", "etrace", "artifacts")}
    payload: dict[str, object] = {
        **base,
        "type": "generation.completed",
        "trace": marks["trace"] if trace is not None else None,
        "evidence": (
            {
                "version": evidence.version,
                "trace": marks["etrace"],
                "artifacts": marks["artifacts"],
            }
            if evidence is not None
            else None
        ),
        "changeAnalysis": (
            event.change_analysis.model_dump(mode="json", by_alias=True)
            if event.change_analysis is not None
            else None
        ),
        **(
            {"actions": [item.model_dump(mode="json") for item in event.actions]}
            if event.actions
            else {}
        ),
    }
    text = _encode(payload)
    shared = evidence is not None and trace is not None and evidence.trace is trace
    trace_text = ""
    if trace is not None:
        trace_text = await _trace_text(trace, path_table=path_table)
        text = text.replace(json.dumps(marks["trace"]), trace_text)
    if evidence is not None:
        etrace_text = (
            trace_text
            if shared and trace is not None
            else await _trace_text(evidence.trace, path_table=path_table)
        )
        artifacts_text = await _list_text(evidence.artifacts, _wire_planned_artifact)
        text = text.replace(json.dumps(marks["etrace"]), etrace_text)
        text = text.replace(json.dumps(marks["artifacts"]), artifacts_text)
    return text


def encode_generation_event(event: ApiGenerationEvent) -> str:
    base = {
        "api_version": API_PROTOCOL_VERSION,
        "request_id": event.request_id,
    }
    if isinstance(event, GenerationStarted):
        return _encode({**base, "type": "generation.started"})
    if isinstance(event, GenerationDiagnostic):
        return _encode(
            {
                **base,
                "type": "generation.diagnostic",
                "diagnostic": _wire_diagnostic(event.diagnostic),
            }
        )
    if isinstance(event, ArtifactStarted):
        return _encode(
            {
                **base,
                "type": "artifact.started",
                "id": event.id,
                "pack": event.pack,
                "artifact": event.artifact,
                "path": event.path,
                "action": event.action,
                "role": event.role,
                "kind": event.kind,
                "trace": [_wire_trace(item) for item in event.trace],
                # Sent only for scaffolds, so clients predating ownership keep working.
                **({"ownership": event.ownership} if event.ownership != "managed" else {}),
            }
        )
    if isinstance(event, ArtifactChunk):
        return _encode(
            {
                **base,
                "type": "artifact.chunk",
                "path": event.path,
                "content": event.content,
                "encoding": event.encoding,
            }
        )
    if isinstance(event, ArtifactCompleted):
        return _encode({**base, "type": "artifact.completed", "path": event.path})
    if isinstance(event, GenerationCompleted):
        return _encode_completed(event, base)
    if isinstance(event, GenerationFailed):
        return _encode(
            {
                **base,
                "type": "generation.failed",
                "message": event.message,
                "trace": (
                    event.trace.model_dump(mode="json", by_alias=True)
                    if event.trace is not None
                    else None
                ),
            }
        )
    raise TypeError(f"unsupported generation event: {type(event).__name__}")
