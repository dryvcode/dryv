"""Shared Phase-0 rendering/event contracts plus canonical engine re-exports.

Engine request, workspace, result, diagnostic, artifact, and capability shapes are
owned by ``dryv.engine.contracts.engine``. This module does not define competing copies.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from dryv.engine.contracts.engine import (
    Diagnostic,
    EngineCapabilities,
    EngineRequest,
    GeneratedArtifact,
    GenerateRequest,
    GenerationResult,
    PlannedArtifact,
    PlannedArtifactTrace,
    PlannedExportMember,
    PlannedGeneratedDependency,
    PlannedPartition,
    PlannedSubject,
    PlannedSymbol,
    PlanRequest,
    PlanResult,
    SourceLocation,
    TextFile,
    TraceReference,
    ValidateRequest,
    ValidationResult,
    VirtualFile,
    VirtualWorkspace,
)

from .json import JsonObject, validate_json_value

CONTRACT_VERSION = "dryv.phase0/v1alpha1"

_EVENT_KINDS = frozenset(
    {"started", "progress", "diagnostic", "artifact", "completed", "failed", "cancelled"}
)


def _require_contract_version(value: str) -> None:
    if value != CONTRACT_VERSION:
        raise ValueError(f"unsupported contract version {value!r}; expected {CONTRACT_VERSION!r}")


def _require_non_empty(value: str, field_name: str) -> None:
    if not value.strip():
        raise ValueError(f"{field_name} must not be empty")


@dataclass(frozen=True, slots=True)
class RenderRequest:
    request_id: str
    renderer: str
    template: TextFile
    context: JsonObject
    options: JsonObject = field(default_factory=JsonObject)
    contract_version: str = CONTRACT_VERSION

    def __post_init__(self) -> None:
        _require_contract_version(self.contract_version)
        _require_non_empty(self.request_id, "request_id")
        _require_non_empty(self.renderer, "renderer")
        validate_json_value(self.context, "context")
        validate_json_value(self.options, "options")


@dataclass(frozen=True, slots=True)
class RenderResult:
    request_id: str
    renderer: str
    diagnostics: tuple[Diagnostic, ...] = field(default_factory=tuple)
    content: str | None = None
    renderer_version: str | None = None
    contract_version: str = CONTRACT_VERSION

    def __post_init__(self) -> None:
        _require_contract_version(self.contract_version)
        _require_non_empty(self.request_id, "request_id")
        _require_non_empty(self.renderer, "renderer")


@dataclass(frozen=True, slots=True)
class GenerationEvent:
    request_id: str
    sequence: int
    kind: str
    message: str | None = None
    progress: float | None = None
    diagnostic: Diagnostic | None = None
    artifact: GeneratedArtifact | None = None
    contract_version: str = CONTRACT_VERSION

    def __post_init__(self) -> None:
        _require_contract_version(self.contract_version)
        _require_non_empty(self.request_id, "request_id")
        if self.sequence < 0:
            raise ValueError("sequence must be zero or greater")
        if self.kind not in _EVENT_KINDS:
            raise ValueError(f"unsupported generation event kind: {self.kind!r}")
        if self.progress is not None and not 0.0 <= self.progress <= 1.0:
            raise ValueError("progress must be between 0.0 and 1.0")
        if self.kind == "diagnostic" and self.diagnostic is None:
            raise ValueError("diagnostic events require diagnostic")
        if self.kind == "artifact" and self.artifact is None:
            raise ValueError("artifact events require artifact")


__all__ = [
    "CONTRACT_VERSION",
    "Diagnostic",
    "EngineCapabilities",
    "EngineRequest",
    "GenerateRequest",
    "GeneratedArtifact",
    "GenerationEvent",
    "GenerationResult",
    "PlanRequest",
    "PlanResult",
    "PlannedArtifact",
    "PlannedArtifactTrace",
    "PlannedExportMember",
    "PlannedGeneratedDependency",
    "PlannedPartition",
    "PlannedSubject",
    "PlannedSymbol",
    "RenderRequest",
    "RenderResult",
    "SourceLocation",
    "TextFile",
    "TraceReference",
    "ValidateRequest",
    "ValidationResult",
    "VirtualFile",
    "VirtualWorkspace",
]
