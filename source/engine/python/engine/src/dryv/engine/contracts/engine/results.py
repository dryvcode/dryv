from __future__ import annotations

from typing import Annotated, Literal, TypeAlias

from pydantic import Field

from dryv.engine.contracts.authoring import AuthoringExecutionPlan
from dryv.engine.contracts.engine.change_analysis import ChangeAnalysis
from dryv.engine.contracts.engine.environment.requirements import EnvironmentRequirement
from dryv.engine.contracts.generation.delivery import DeliveryPlan
from dryv.engine.contracts.generation.packs.selection import SelectionSubject
from dryv.engine.contracts.semantic.common import ContractModel

from .files import LogicalPath
from .requests import ENGINE_CONTRACT_VERSION
from .tracing import GenerationTrace

DiagnosticSeverity: TypeAlias = Literal["info", "warning", "error"]
ArtifactAction: TypeAlias = Literal["write", "delete"]
PrepareState: TypeAlias = Literal["ready", "needs_environment", "blocked"]
PlannedArtifactMode: TypeAlias = Literal["raw", "rendered"]
PlannedPartitionAxis: TypeAlias = Literal["subject", "all", "feature", "group", "scope", "global"]


class SourceLocation(ContractModel):
    path: LogicalPath
    line: int | None = Field(default=None, ge=1)
    column: int | None = Field(default=None, ge=1)


class Diagnostic(ContractModel):
    severity: DiagnosticSeverity
    code: str = Field(min_length=1)
    message: str = Field(min_length=1)
    source: str = Field(min_length=1)
    location: SourceLocation | None = None


class TraceReference(ContractModel):
    kind: str = Field(min_length=1)
    id: str = Field(min_length=1)
    reason: str | None = None


class PlannedSubject(ContractModel):
    subject: SelectionSubject
    ref: str = Field(min_length=1)
    part: str | None = Field(default=None, min_length=1)


class PlannedPartition(ContractModel):
    axis: PlannedPartitionAxis
    key: str = Field(min_length=1)
    subject: SelectionSubject | None = None


class PlannedSymbol(ContractModel):
    key: str | None = Field(default=None, min_length=1)
    value: str = Field(min_length=1)


class PlannedGeneratedDependency(ContractModel):
    template: str = Field(min_length=1)
    consumer: PlannedSubject
    subject: PlannedSubject
    path: LogicalPath
    symbols: list[PlannedSymbol] = Field(default_factory=list)
    pack: str | None = Field(default=None, min_length=1)
    """Activation of the providing pack, for a dependency through a bound slot."""
    slot: str | None = Field(default=None, min_length=1)
    """The bound slot, for a dependency on another pack's file."""


class PlannedExportMember(ContractModel):
    template: str | None = Field(default=None, min_length=1)
    path: LogicalPath
    symbols: list[PlannedSymbol] = Field(default_factory=list)


class PlannedArtifactTrace(ContractModel):
    pack_activation: str = Field(
        validation_alias="packActivation", serialization_alias="packActivation", min_length=1
    )
    pack_key: str = Field(validation_alias="packKey", serialization_alias="packKey", min_length=1)
    template: str | None = Field(default=None, min_length=1)
    selection: str | None = Field(default=None, min_length=1)
    source: LogicalPath
    output_name: str | None = Field(
        default=None, validation_alias="outputName", serialization_alias="outputName"
    )
    output_path: list[str] = Field(
        default_factory=list, validation_alias="outputPath", serialization_alias="outputPath"
    )
    renderer_extension: str | None = Field(
        default=None, validation_alias="rendererExtension", serialization_alias="rendererExtension"
    )


class PlannedArtifact(ContractModel):
    id: str = Field(min_length=1)
    pack: str = Field(min_length=1)
    pack_key: str = Field(validation_alias="packKey", serialization_alias="packKey", min_length=1)
    template: str | None = Field(default=None, min_length=1)
    source: LogicalPath
    path: LogicalPath
    mode: PlannedArtifactMode
    ownership: Literal["managed", "scaffold"] = "managed"
    renderer: str | None = Field(default=None, min_length=1)
    partition: PlannedPartition | None = None
    subjects: list[PlannedSubject] = Field(default_factory=list)
    symbols: list[PlannedSymbol] = Field(default_factory=list)
    dependencies: list[PlannedGeneratedDependency] = Field(default_factory=list)
    exports: list[PlannedExportMember] = Field(default_factory=list)
    trace: PlannedArtifactTrace


class GeneratedTextArtifact(ContractModel):
    kind: Literal["text"] = "text"
    id: str = Field(min_length=1)
    action: Literal["write"] = "write"
    ownership: Literal["managed", "scaffold"] = "managed"
    pack: str = Field(min_length=1)
    artifact: str = Field(min_length=1)
    path: LogicalPath
    role: str = Field(min_length=1)
    content: str
    trace: list[TraceReference] = Field(default_factory=list)


class GeneratedBinaryArtifact(ContractModel):
    kind: Literal["binary"] = "binary"
    id: str = Field(min_length=1)
    action: Literal["write"] = "write"
    ownership: Literal["managed", "scaffold"] = "managed"
    pack: str = Field(min_length=1)
    artifact: str = Field(min_length=1)
    path: LogicalPath
    role: str = Field(min_length=1)
    content: bytes
    trace: list[TraceReference] = Field(default_factory=list)


class DeletedArtifact(ContractModel):
    kind: Literal["delete"] = "delete"
    id: str = Field(min_length=1)
    action: Literal["delete"] = "delete"
    pack: str = Field(min_length=1)
    artifact: str = Field(min_length=1)
    path: LogicalPath
    role: str = Field(min_length=1)
    trace: list[TraceReference] = Field(default_factory=list)


GeneratedArtifact: TypeAlias = Annotated[
    GeneratedTextArtifact | GeneratedBinaryArtifact | DeletedArtifact,
    Field(discriminator="kind"),
]


class PrepareResult(ContractModel):
    contract_version: Literal["dryv.engine/v1alpha1"] = ENGINE_CONTRACT_VERSION
    request_id: str = Field(min_length=1)
    state: PrepareState
    requirements: list[EnvironmentRequirement] = Field(default_factory=list)
    authoring: AuthoringExecutionPlan | None = None
    authoring_sources: dict[str, AuthoringExecutionPlan] = Field(
        default_factory=dict,
        validation_alias="authoringSources",
        serialization_alias="authoringSources",
    )
    """Execution plans for authored sources beyond the active one, by declared source name."""
    diagnostics: list[Diagnostic] = Field(default_factory=list)


class ValidationResult(ContractModel):
    contract_version: Literal["dryv.engine/v1alpha1"] = ENGINE_CONTRACT_VERSION
    request_id: str = Field(min_length=1)
    valid: bool
    diagnostics: list[Diagnostic] = Field(default_factory=list)


class PlanResult(ContractModel):
    deliveries: list[DeliveryPlan] = Field(default_factory=list)
    contract_version: Literal["dryv.engine/v1alpha1"] = ENGINE_CONTRACT_VERSION
    request_id: str = Field(min_length=1)
    success: bool
    artifacts: list[PlannedArtifact] = Field(default_factory=list)
    diagnostics: list[Diagnostic] = Field(default_factory=list)


class ActionInvocation(ContractModel):
    argv: list[str] = Field(min_length=1)
    scope: Literal["runtime", "dev"] | None = None
    optional: bool = False


class ResolvedAction(ContractModel):
    stage: Literal["files", "final"]
    id: str = Field(min_length=1)
    destination: str = Field(min_length=1)
    directory: str = Field(min_length=1)
    origins: list[str] = Field(default_factory=list)
    candidate: str | None = None
    files: list[str] = Field(default_factory=list)
    invocations: list[ActionInvocation] = Field(default_factory=list)


class GenerationEvidence(ContractModel):
    version: Literal["dryv.generation-evidence/v1alpha1"] = "dryv.generation-evidence/v1alpha1"
    trace: GenerationTrace
    artifacts: list[PlannedArtifact] = Field(default_factory=list)


class GenerationResult(ContractModel):
    contract_version: Literal["dryv.engine/v1alpha1"] = ENGINE_CONTRACT_VERSION
    request_id: str = Field(min_length=1)
    success: bool
    artifacts: list[GeneratedArtifact] = Field(default_factory=list)
    diagnostics: list[Diagnostic] = Field(default_factory=list)
    trace: GenerationTrace | None = None
    evidence: GenerationEvidence | None = None
    change_analysis: ChangeAnalysis | None = Field(
        default=None, validation_alias="changeAnalysis", serialization_alias="changeAnalysis"
    )
    actions: list[ResolvedAction] = Field(default_factory=list)
