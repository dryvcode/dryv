from __future__ import annotations

from typing import Annotated, ClassVar, Literal, TypeAlias

from pydantic import Field

from dryv.engine.contracts.semantic.foundation.common import (
    ContractModel,
    RoledMetadata,
)
from dryv.engine.contracts.semantic.foundation.refs import (
    EventRef,
    FeatureRef,
    GroupRef,
    OperationRef,
    PolicyRef,
    WorkflowPortRef,
    WorkflowRef,
    WorkflowStepRef,
)
from dryv.engine.contracts.semantic.foundation.roles import WORKFLOW_ROLES
from dryv.engine.contracts.semantic.foundation.usage import Duration

from .ports import ValuePort


class WorkflowInputSource(ContractModel):
    path: list[str] = Field(default_factory=list)
    kind: Literal["workflow-input"] = "workflow-input"
    port: WorkflowPortRef


class StepOutputSource(ContractModel):
    path: list[str] = Field(default_factory=list)
    kind: Literal["step-output"] = "step-output"
    step: WorkflowStepRef
    index: int = Field(ge=0)


class EventPayloadSource(ContractModel):
    path: list[str] = Field(default_factory=list)
    kind: Literal["event-payload"] = "event-payload"
    step: WorkflowStepRef


WorkflowValueSource: TypeAlias = Annotated[
    WorkflowInputSource | StepOutputSource | EventPayloadSource,
    Field(discriminator="kind"),
]


class StepInputBinding(ContractModel):
    target: int = Field(ge=0)
    source: WorkflowValueSource


class WorkflowOutputBinding(ContractModel):
    target: WorkflowPortRef
    source: WorkflowValueSource


class StepCompensation(ContractModel):
    operation: OperationRef
    inputs: list[StepInputBinding] = Field(default_factory=list)


class OperationStep(ContractModel):
    compensation: StepCompensation | None = None
    kind: Literal["operation"] = "operation"
    operation: OperationRef
    inputs: list[StepInputBinding] = Field(default_factory=list)


class WorkflowStep(ContractModel):
    compensation: StepCompensation | None = None
    kind: Literal["workflow"] = "workflow"
    workflow: WorkflowRef
    inputs: list[StepInputBinding] = Field(default_factory=list)


class WaitCorrelation(ContractModel):
    event_path: list[str] = Field(default_factory=list)
    source: WorkflowValueSource


class WaitStep(ContractModel):
    correlation: list[WaitCorrelation] = Field(default_factory=list)
    kind: Literal["wait"] = "wait"
    event: EventRef
    timeout: Duration | None = None


class ForkStep(ContractModel):
    kind: Literal["fork"] = "fork"
    join: WorkflowStepRef


class JoinOutputBinding(ContractModel):
    branch: WorkflowStepRef
    target: int = Field(ge=0)
    source: WorkflowValueSource


class JoinStep(ContractModel):
    kind: Literal["join"] = "join"
    fork: WorkflowStepRef
    mode: Literal["all", "first-success"]
    outputs: list[ValuePort] = Field(default_factory=list)
    bindings: list[JoinOutputBinding] = Field(default_factory=list)


Step: TypeAlias = Annotated[
    OperationStep | WorkflowStep | WaitStep | ForkStep | JoinStep,
    Field(discriminator="kind"),
]


class WorkflowTransition(ContractModel):
    from_ref: WorkflowStepRef = Field(validation_alias="from", serialization_alias="from")
    to: WorkflowStepRef
    when: PolicyRef | None = None


WorkflowRole: TypeAlias = Literal["saga", "process", "approval", "scheduled"]


class Workflow(RoledMetadata):
    role_words: ClassVar[frozenset[str]] = WORKFLOW_ROLES
    on_failure: Literal["park", "compensate"] = "park"
    on_cancel: Literal["cancel", "compensate"] = "cancel"
    on_race_loss: Literal["retain", "compensate"] = "retain"
    group: GroupRef
    role: WorkflowRole | None = None
    feature: FeatureRef | None = None
    description: str | None = None
    inputs: list[ValuePort] = Field(default_factory=list)
    outputs: list[ValuePort] = Field(default_factory=list)
    output_bindings: list[WorkflowOutputBinding] = Field(default_factory=list)
    start: WorkflowStepRef
    steps: dict[str, Step] = Field(min_length=1)
    transitions: list[WorkflowTransition] = Field(default_factory=list)
