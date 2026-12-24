"""The contract's types and the Engine's models must carry the same fields and values."""

import base64
from enum import Enum
from typing import Literal, get_args, get_origin

import pytest
import dryv_engine_stdio
from dryv_types import models
from pydantic import BaseModel

from dryv.engine.contracts.generation import delivery
from dryv.engine.contracts.authoring import plan as authoring
from dryv.engine.contracts.engine.environment import capabilities
from dryv.engine.contracts.engine.environment import requirements as env
from dryv.engine.contracts.engine import (
    change_analysis,
    files,
    requests,
    results,
    tracing,
)

# What the protocol replaces: the method names the operation, the handshake the version.
PROTOCOL_FIELDS = {"contract_version", "operation"}
# A contract union tags its member outside the value.
UNION_FIELDS = {"kind", "action"}

PAIRS: list[tuple[type[BaseModel], type[BaseModel]]] = [
    (models.EngineValidateRequest, requests.ValidateRequest),
    (models.EnginePlanRequest, requests.PlanRequest),
    (models.EngineGenerateRequest, requests.GenerateRequest),
    (models.EngineProject, requests.EngineProject),
    (models.EngineWorkspace, files.VirtualWorkspace),
    (models.EngineTextFile, files.TextFile),
    (models.EngineBinaryFile, files.BinaryFile),
    (models.EngineValidationResult, results.ValidationResult),
    (models.EnginePlanResult, results.PlanResult),
    (models.EngineDeliveryPlan, delivery.DeliveryPlan),
    (models.EngineContractFact, delivery.ContractFact),
    (models.EngineResponsibility, delivery.Responsibility),
    (models.EngineGenerationResult, results.GenerationResult),
    (models.EngineSourceLocation, results.SourceLocation),
    (models.EngineDiagnostic, results.Diagnostic),
    (models.EngineTraceReference, results.TraceReference),
    (models.EnginePlannedSubject, results.PlannedSubject),
    (models.EnginePlannedPartition, results.PlannedPartition),
    (models.EnginePlannedSymbol, results.PlannedSymbol),
    (models.EnginePlannedDependency, results.PlannedGeneratedDependency),
    (models.EnginePlannedExport, results.PlannedExportMember),
    (models.EnginePlannedArtifactTrace, results.PlannedArtifactTrace),
    (models.EnginePlannedArtifact, results.PlannedArtifact),
    (models.EngineTextArtifact, results.GeneratedTextArtifact),
    (models.EngineBinaryArtifact, results.GeneratedBinaryArtifact),
    (models.EngineDeletedArtifact, results.DeletedArtifact),
    (models.EngineInvocation, results.ActionInvocation),
    (models.EngineAction, results.ResolvedAction),
    (models.EngineEvidence, results.GenerationEvidence),
    (models.EngineTrace, tracing.GenerationTrace),
    (models.EngineTraceNode, tracing.GenerationTraceNode),
    (models.EngineContextValue, tracing.ContextValueTrace),
    (models.EngineSemanticRecord, tracing.SemanticRecordFingerprint),
    (models.EngineRecordLocation, tracing.AuthoringSourceLocation),
    (models.EngineSourceProvenance, tracing.AuthoringSourceProvenance),
    (models.EngineDeterminant, tracing.DeterminantFingerprint),
    (models.EngineArtifactTrace, tracing.ArtifactGenerationTrace),
    (models.EngineReplayDigest, tracing.ReplayDigest),
    (models.EngineMetric, tracing.GenerationMetric),
    (models.EngineChangeCause, change_analysis.ChangeCause),
    (models.EngineGeneratedEffect, change_analysis.GeneratedEffect),
    (models.EngineChangeAnalysis, change_analysis.ChangeAnalysis),
    (models.EnginePrepareRequest, requests.PrepareRequest),
    (models.EnginePrepareResult, results.PrepareResult),
    (models.EngineEnvironmentReport, capabilities.EnvironmentReport),
    (models.EngineEnvironmentCapabilities, capabilities.EnvironmentCapabilities),
    (models.EnginePackageFact, capabilities.PackageFact),
    (models.EngineExecutableFact, capabilities.ExecutableFact),
    (models.EngineProviderFact, capabilities.ProviderFact),
    (models.EngineAuthoringPlan, authoring.AuthoringExecutionPlan),
    (models.EngineResourceReadRequirement, env.ResourceReadRequirement),
    (models.EngineResourceStatRequirement, env.ResourceStatRequirement),
    (models.EngineResourceListRequirement, env.ResourceListRequirement),
    (models.EnginePackageInspectRequirement, env.PackageInspectRequirement),
    (models.EnginePackageInstallRequirement, env.PackageInstallRequirement),
    (models.EngineExecutableResolveRequirement, env.ExecutableResolveRequirement),
    (models.EngineExecutableVersionRequirement, env.ExecutableVersionRequirement),
    (models.EngineProviderEnsureRequirement, env.ProviderEnsureRequirement),
    (models.EngineProcessSpawnRequirement, env.ProcessSpawnRequirement),
    (models.EngineProcessCancelRequirement, env.ProcessCancelRequirement),
    (models.EngineArchivePackRequirement, env.ArchivePackRequirement),
    (models.EngineArchiveUnpackRequirement, env.ArchiveUnpackRequirement),
    (models.EngineWorkspaceApplyRequirement, env.WorkspaceApplyRequirement),
    (models.EngineUserApprovalRequirement, env.UserApprovalRequirement),
]


def literals(annotation: object) -> set[object]:
    if get_origin(annotation) is Literal:
        return set(get_args(annotation))
    return {value for inner in get_args(annotation) for value in literals(inner)}


def enum_values(annotation: object) -> set[object]:
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        return {member.value for member in annotation}
    return {value for inner in get_args(annotation) for value in enum_values(inner)}


@pytest.mark.parametrize(("wire", "engine"), PAIRS, ids=lambda model: model.__name__)
def test_same_fields_and_values(wire: type[BaseModel], engine: type[BaseModel]) -> None:
    omitted = set() if engine is delivery.Responsibility else set(PROTOCOL_FIELDS)
    wire_only = {"build_id", "source_builds"} if "Request" in engine.__name__ else set()
    if "Artifact" in engine.__name__ and engine.__name__.startswith(
        ("Generated", "Deleted")
    ):
        omitted |= UNION_FIELDS
    if engine in (files.TextFile, files.BinaryFile):
        omitted |= UNION_FIELDS
    if engine.__module__ == env.__name__:
        omitted.add("operation")
    if engine not in (
        requests.ValidateRequest,
        requests.PlanRequest,
        requests.GenerateRequest,
    ):
        wire_only = set()
    assert set(wire.model_fields) - wire_only == set(engine.model_fields) - omitted
    for name, field in wire.model_fields.items():
        if values := enum_values(field.annotation):
            assert values == literals(engine.model_fields[name].annotation), name


def test_files_become_the_engine_shape() -> None:
    encoded = base64.b64encode(b"\x00\xff").decode("ascii")
    params = models.EngineValidateRequest.model_validate(
        {
            "request_id": "r",
            "project": {
                "entrypoint": "dryv.yaml",
                "workspace": {
                    "files": [
                        {
                            "kind": "text",
                            "value": {"path": "dryv.yaml", "content": "a"},
                        },
                        {
                            "kind": "binary",
                            "value": {"path": "logo", "content": encoded},
                        },
                    ]
                },
            },
        }
    )
    request = requests.ValidateRequest.model_validate(dryv_engine_stdio.engine_request(params))
    text, binary = request.project.workspace.files
    assert isinstance(text, files.TextFile)
    assert isinstance(binary, files.BinaryFile)
    assert binary.content == b"\x00\xff"
