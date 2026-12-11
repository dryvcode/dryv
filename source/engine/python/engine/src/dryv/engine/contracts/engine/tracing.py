from __future__ import annotations

from typing import Literal, TypeAlias

from pydantic import Field

from dryv.engine.contracts.semantic.common import ContractModel

TracePhase: TypeAlias = Literal[
    "semantic",
    "selection",
    "planning",
    "analysis",
    "context",
    "render",
    "write",
    "diagnostic",
]
TraceProvenance: TypeAlias = Literal[
    "semantic",
    "semantic-derived",
    "planning",
    "scope-metadata",
    "presentation",
]


class GenerationTraceNode(ContractModel):
    id: str = Field(min_length=1)
    phase: TracePhase
    subject: str = Field(min_length=1)
    references: list[str] = Field(default_factory=list)
    reason: str | None = None


class ContextValueTrace(ContractModel):
    path: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    provenance: TraceProvenance
    semantic_refs: list[str] = Field(
        default_factory=list, validation_alias="semanticRefs", serialization_alias="semanticRefs"
    )


class SemanticRecordFingerprint(ContractModel):
    source: str | None = None
    kind: str = Field(min_length=1)
    ref: str = Field(min_length=1)
    digest: str = Field(pattern=r"^sha256:[a-f0-9]{64}$")


class AuthoringSourceLocation(ContractModel):
    path: str = Field(min_length=1)
    line: int | None = Field(default=None, ge=1)
    column: int | None = Field(default=None, ge=1)


class AuthoringSourceProvenance(ContractModel):
    ref: str = Field(min_length=1)
    location: AuthoringSourceLocation | None = None
    available: bool


class DeterminantFingerprint(ContractModel):
    kind: Literal[
        "pack",
        "usage",
        "capability-binding",
        "planning",
        "template-resource",
        "renderer-provider",
        "renderer-configuration",
        "requirements",
        "context",
        "rendered",
    ]
    subject: str = Field(min_length=1)
    digest: str = Field(pattern=r"^sha256:[a-f0-9]{64}$")


class ArtifactGenerationTrace(ContractModel):
    source: str | None = None
    artifact: str = Field(min_length=1)
    path: str = Field(min_length=1)
    node_ids: list[str] = Field(
        default_factory=list, validation_alias="nodeIds", serialization_alias="nodeIds"
    )
    requested_paths: list[str] = Field(
        default_factory=list,
        validation_alias="requestedPaths",
        serialization_alias="requestedPaths",
    )
    materialized_paths: list[str] = Field(
        default_factory=list,
        validation_alias="materializedPaths",
        serialization_alias="materializedPaths",
    )
    unmaterialized_paths: list[str] = Field(
        default_factory=list,
        validation_alias="unmaterializedPaths",
        serialization_alias="unmaterializedPaths",
    )
    context: list[ContextValueTrace] = Field(default_factory=list)
    determinants: list[DeterminantFingerprint] = Field(default_factory=list)


class ReplayDigest(ContractModel):
    kind: Literal[
        "semantic",
        "pack",
        "template-closure",
        "requirements",
        "plan",
        "context",
        "rendered",
    ]
    subject: str = Field(min_length=1)
    digest: str = Field(pattern=r"^sha256:[a-f0-9]{64}$")


class GenerationMetric(ContractModel):
    name: str = Field(min_length=1)
    value: int | float = Field(ge=0)
    unit: Literal["count", "bytes", "milliseconds"]
    artifact: str | None = None


class GenerationTrace(ContractModel):
    version: Literal["dryv.trace/v1alpha1"] = "dryv.trace/v1alpha1"
    nodes: list[GenerationTraceNode] = Field(default_factory=list)
    artifacts: list[ArtifactGenerationTrace] = Field(default_factory=list)
    semantic_records: list[SemanticRecordFingerprint] = Field(
        default_factory=list,
        validation_alias="semanticRecords",
        serialization_alias="semanticRecords",
    )
    authoring_provenance: list[AuthoringSourceProvenance] = Field(
        default_factory=list,
        validation_alias="authoringProvenance",
        serialization_alias="authoringProvenance",
    )
    replay: list[ReplayDigest] = Field(default_factory=list)
    metrics: list[GenerationMetric] = Field(default_factory=list)
    values_redacted: Literal[True] = Field(
        default=True, validation_alias="valuesRedacted", serialization_alias="valuesRedacted"
    )
