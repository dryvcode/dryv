"""Typed WebSocket contracts for client-facing generation streams."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, TypeAlias

from dryv.engine.contracts.engine import (
    ChangeAnalysis,
    Diagnostic,
    GenerateRequest,
    GenerationEvidence,
    GenerationTrace,
    ResolvedAction,
    TraceReference,
)


@dataclass(frozen=True, slots=True)
class GenerationStart:
    request: GenerateRequest
    omit_completion_trace: bool = True
    """Send `trace: null` in `generation.completed` when `evidence.trace` carries the same trace (the default).

    `False` keeps the older shape, with the trace repeated at the top level.
    """
    stream_artifacts: bool = False
    """Opt-in: send each artifact's events as the Engine completes it, before the whole run has finished."""
    path_table: bool = False
    """Opt-in: send each trace path once in a `paths` table; artifact traces then hold positions in it."""


@dataclass(frozen=True, slots=True)
class GenerationStarted:
    request_id: str

    def __post_init__(self) -> None:
        if not self.request_id.strip():
            raise ValueError("request_id must not be empty")


@dataclass(frozen=True, slots=True)
class GenerationDiagnostic:
    request_id: str
    diagnostic: Diagnostic

    def __post_init__(self) -> None:
        if not self.request_id.strip():
            raise ValueError("request_id must not be empty")


ArtifactKind: TypeAlias = Literal["text", "binary", "delete"]


@dataclass(frozen=True, slots=True)
class ArtifactStarted:
    request_id: str
    id: str
    pack: str
    artifact: str
    path: str
    action: str
    role: str
    kind: ArtifactKind
    trace: tuple[TraceReference, ...] = ()
    ownership: Literal["managed", "scaffold"] = "managed"

    def __post_init__(self) -> None:
        if not self.request_id.strip():
            raise ValueError("request_id must not be empty")
        if not self.id.strip():
            raise ValueError("id must not be empty")
        if not self.pack.strip():
            raise ValueError("pack must not be empty")
        if not self.artifact.strip():
            raise ValueError("artifact must not be empty")
        if not self.path.strip():
            raise ValueError("path must not be empty")
        if self.action not in {"write", "delete"}:
            raise ValueError("action must be write or delete")
        if not self.role.strip():
            raise ValueError("role must not be empty")
        if self.kind not in {"text", "binary", "delete"}:
            raise ValueError("kind must be text, binary, or delete")
        if self.action == "delete" and self.kind != "delete":
            raise ValueError("delete artifact events must use kind=delete")
        if self.action == "write" and self.kind == "delete":
            raise ValueError("write artifact events must use text or binary kind")


ArtifactChunkEncoding: TypeAlias = Literal["text", "base64"]


@dataclass(frozen=True, slots=True)
class ArtifactChunk:
    request_id: str
    path: str
    content: str
    encoding: ArtifactChunkEncoding = "text"

    def __post_init__(self) -> None:
        if not self.request_id.strip():
            raise ValueError("request_id must not be empty")
        if not self.path.strip():
            raise ValueError("path must not be empty")


@dataclass(frozen=True, slots=True)
class ArtifactCompleted:
    request_id: str
    path: str

    def __post_init__(self) -> None:
        if not self.request_id.strip():
            raise ValueError("request_id must not be empty")
        if not self.path.strip():
            raise ValueError("path must not be empty")


@dataclass(frozen=True, slots=True)
class GenerationCompleted:
    request_id: str
    trace: GenerationTrace | None = None
    evidence: GenerationEvidence | None = None
    change_analysis: ChangeAnalysis | None = None
    actions: tuple[ResolvedAction, ...] = ()

    def __post_init__(self) -> None:
        if not self.request_id.strip():
            raise ValueError("request_id must not be empty")


@dataclass(frozen=True, slots=True)
class GenerationFailed:
    request_id: str
    message: str
    trace: GenerationTrace | None = None

    def __post_init__(self) -> None:
        if not self.request_id.strip():
            raise ValueError("request_id must not be empty")
        if not self.message.strip():
            raise ValueError("message must not be empty")


ApiGenerationEvent: TypeAlias = (
    GenerationStarted
    | GenerationDiagnostic
    | ArtifactStarted
    | ArtifactChunk
    | ArtifactCompleted
    | GenerationCompleted
    | GenerationFailed
)
