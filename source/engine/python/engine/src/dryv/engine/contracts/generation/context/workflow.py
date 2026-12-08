from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from dryv.engine.contracts.generation.context.common import (
    ContextModel,
    NameContext,
    OwnedSemanticContext,
    SemanticLinkContext,
)
from dryv.engine.contracts.generation.context.operation import SecondsContext
from dryv.engine.contracts.generation.context.values import (
    ValuePortContext,
    WorkflowPortLinkContext,
    WorkflowStepLinkContext,
)
from dryv.engine.contracts.semantic.behavior.workflows import WorkflowRole


class WorkflowValueSourceContext(ContextModel):
    kind: Literal["workflow-input", "step-output", "event-payload"]
    port: WorkflowPortLinkContext | None
    step: WorkflowStepLinkContext | None
    index: int | None

    @model_validator(mode="after")
    def validate_variant(self) -> WorkflowValueSourceContext:
        if self.kind == "workflow-input":
            if self.port is None or self.step is not None or self.index is not None:
                raise ValueError("workflow-input source requires only a workflow port")
            return self
        if self.step is None or self.port is not None or self.index is None:
            raise ValueError("step/event sources require step and output index")
        return self


class StepInputBindingContext(ContextModel):
    target: int
    source: WorkflowValueSourceContext


class WorkflowStepContext(ContextModel):
    name: NameContext
    kind: Literal["operation", "workflow", "wait", "fork", "join"]
    operation: SemanticLinkContext | None
    workflow: SemanticLinkContext | None
    event: SemanticLinkContext | None
    timeout: SecondsContext
    inputs: list[StepInputBindingContext]

    @model_validator(mode="after")
    def validate_variant(self) -> WorkflowStepContext:
        branches = {
            "operation": self.operation,
            "workflow": self.workflow,
            "wait": self.event,
        }
        active = [name for name, value in branches.items() if value is not None]
        if self.kind in {"fork", "join"}:
            if active:
                raise ValueError("fork/join nodes do not target operations or events")
            return self
        if active != [self.kind]:
            raise ValueError("exactly the workflow-step target matching kind must be populated")
        return self


class WorkflowTransitionContext(ContextModel):
    from_step: WorkflowStepLinkContext = Field(validation_alias="from", serialization_alias="from")
    to: WorkflowStepLinkContext
    policy: SemanticLinkContext | None


class WorkflowOutputBindingContext(ContextModel):
    target: WorkflowPortLinkContext
    source: WorkflowValueSourceContext


class WorkflowContext(OwnedSemanticContext):
    role: WorkflowRole | None
    inputs: list[ValuePortContext]
    outputs: list[ValuePortContext]
    start: WorkflowStepLinkContext
    steps: list[WorkflowStepContext]
    transitions: list[WorkflowTransitionContext]
    output_bindings: list[WorkflowOutputBindingContext]
