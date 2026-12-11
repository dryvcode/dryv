from __future__ import annotations

from typing import Literal, TypeAlias

from pydantic import Field

from dryv.engine.contracts.semantic.common import ContractModel

ChangeCauseKind: TypeAlias = Literal[
    "semantic-record",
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
GeneratedEffectKind: TypeAlias = Literal[
    "artifact-introduced",
    "artifact-removed",
    "artifact-changed",
    "path-changed",
    "symbol-changed",
    "generated-dependency-changed",
    "export-changed",
    "generated-dependent-affected",
]


class ChangeCause(ContractModel):
    id: str = Field(min_length=1)
    kind: ChangeCauseKind
    subject: str = Field(min_length=1)
    previous_digest: str | None = Field(
        default=None, validation_alias="previousDigest", serialization_alias="previousDigest"
    )
    current_digest: str | None = Field(
        default=None, validation_alias="currentDigest", serialization_alias="currentDigest"
    )
    affected_artifacts: list[str] = Field(
        default_factory=list,
        validation_alias="affectedArtifacts",
        serialization_alias="affectedArtifacts",
    )


class GeneratedEffect(ContractModel):
    id: str = Field(min_length=1)
    kind: GeneratedEffectKind
    artifact: str = Field(min_length=1)
    previous_path: str | None = Field(
        default=None, validation_alias="previousPath", serialization_alias="previousPath"
    )
    current_path: str | None = Field(
        default=None, validation_alias="currentPath", serialization_alias="currentPath"
    )
    causes: list[str] = Field(default_factory=list)


class ChangeAnalysis(ContractModel):
    version: Literal["dryv.change-analysis/v1alpha1"] = "dryv.change-analysis/v1alpha1"
    causes: list[ChangeCause] = Field(default_factory=list)
    effects: list[GeneratedEffect] = Field(default_factory=list)
