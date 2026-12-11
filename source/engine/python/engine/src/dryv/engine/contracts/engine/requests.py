from __future__ import annotations

from typing import Annotated, Literal, TypeAlias

from pydantic import Field, model_validator

from dryv.engine.contracts.engine.environment.capabilities import EnvironmentReport
from dryv.engine.contracts.semantic.common import ContractModel

from .files import LogicalPath, TextFile, VirtualWorkspace
from .tracing import AuthoringSourceLocation, GenerationTrace

ENGINE_CONTRACT_VERSION: Literal["dryv.engine/v1alpha1"] = "dryv.engine/v1alpha1"


class EngineProject(ContractModel):
    entrypoint: LogicalPath = "dryv.yaml"
    workspace: VirtualWorkspace
    # Where each authored record was declared: authoring source name -> semantic ref -> location.
    # Materializing an authored build fills this so generation traces can point back at the contract.
    authoring_locations: dict[str, dict[str, AuthoringSourceLocation]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_entrypoint(self) -> EngineProject:
        for file in self.workspace.files:
            if file.path != self.entrypoint:
                continue
            if not isinstance(file, TextFile):
                raise ValueError(
                    f"engine project entrypoint '{self.entrypoint}' must be a text file"
                )
            return self
        raise ValueError(
            f"workspace does not contain engine project entrypoint '{self.entrypoint}'"
        )


class PrepareRequest(ContractModel):
    contract_version: Literal["dryv.engine/v1alpha1"] = ENGINE_CONTRACT_VERSION
    operation: Literal["prepare"] = "prepare"
    request_id: str = Field(min_length=1)
    project: EngineProject
    environment: EnvironmentReport


class ValidateRequest(ContractModel):
    contract_version: Literal["dryv.engine/v1alpha1"] = ENGINE_CONTRACT_VERSION
    operation: Literal["validate"] = "validate"
    request_id: str = Field(min_length=1)
    project: EngineProject


class PlanRequest(ContractModel):
    contract_version: Literal["dryv.engine/v1alpha1"] = ENGINE_CONTRACT_VERSION
    operation: Literal["plan"] = "plan"
    request_id: str = Field(min_length=1)
    project: EngineProject


class GenerateRequest(ContractModel):
    contract_version: Literal["dryv.engine/v1alpha1"] = ENGINE_CONTRACT_VERSION
    operation: Literal["generate"] = "generate"
    request_id: str = Field(min_length=1)
    project: EngineProject
    previous_trace: GenerationTrace | None = None


EngineRequest: TypeAlias = Annotated[
    PrepareRequest | ValidateRequest | PlanRequest | GenerateRequest,
    Field(discriminator="operation"),
]
