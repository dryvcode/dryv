"""Typed authored behavior workflow contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, TypeAlias

from dryv.author.contracts.behavior.operation import ValuePortState
from dryv.author.contracts.foundation.common import (
    DeclRef,
    DurationState,
    NoteState,
    WorkflowPortRefState,
    WorkflowStepRefState,
)


@dataclass(frozen=True, slots=True)
class WorkflowInputSourceState:
    port: WorkflowPortRefState
    kind: Literal["workflow-input"] = "workflow-input"
    path: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True)
class StepOutputSourceState:
    step: WorkflowStepRefState
    index: int
    kind: Literal["step-output"] = "step-output"
    path: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True)
class EventPayloadSourceState:
    step: WorkflowStepRefState
    kind: Literal["event-payload"] = "event-payload"
    path: tuple[str, ...] | None = None


WorkflowValueSourceState: TypeAlias = (
    WorkflowInputSourceState | StepOutputSourceState | EventPayloadSourceState
)


@dataclass(frozen=True, slots=True)
class StepInputBindingState:
    target: int
    source: WorkflowValueSourceState


@dataclass(frozen=True, slots=True)
class WorkflowOutputBindingState:
    target: WorkflowPortRefState
    source: WorkflowValueSourceState


@dataclass(frozen=True, slots=True)
class StepCompensationState:
    operation: DeclRef
    inputs: tuple[StepInputBindingState, ...] = ()


@dataclass(frozen=True, slots=True)
class OperationStepState:
    compensation: StepCompensationState | None = field(default=None, kw_only=True)
    operation: DeclRef
    inputs: tuple[StepInputBindingState, ...] = ()
    kind: Literal["operation"] = "operation"


@dataclass(frozen=True, slots=True)
class NestedWorkflowStepState:
    compensation: StepCompensationState | None = field(default=None, kw_only=True)
    workflow: DeclRef
    inputs: tuple[StepInputBindingState, ...] = ()
    kind: Literal["workflow"] = "workflow"


@dataclass(frozen=True, slots=True, kw_only=True)
class WaitStepState:
    correlation: tuple[WaitCorrelationState, ...] | None = None
    event: DeclRef
    timeout: DurationState | None = None
    kind: Literal["wait"] = "wait"


StepState: TypeAlias = (
    "OperationStepState | NestedWorkflowStepState | WaitStepState | ForkStepState | JoinStepState"
)


@dataclass(frozen=True, slots=True, kw_only=True)
class TransitionState:
    from_: WorkflowStepRefState = field(metadata={"key": "from"})
    to: WorkflowStepRefState
    when: DeclRef | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class WorkflowState:
    on_failure: Literal["park", "compensate"] | None = field(default=None, kw_only=True)
    on_cancel: Literal["cancel", "compensate"] | None = field(default=None, kw_only=True)
    on_race_loss: Literal["retain", "compensate"] | None = field(default=None, kw_only=True)
    role: str | None = None
    start: WorkflowStepRefState
    steps: dict[str, StepState]
    group: DeclRef | None = None
    feature: DeclRef | None = None
    tags: tuple[str, ...] | None = None
    roles: tuple[str, ...] | None = None
    notes: tuple[NoteState, ...] | None = None
    description: str | None = None
    inputs: tuple[ValuePortState, ...] = ()
    outputs: tuple[ValuePortState, ...] = ()
    output_bindings: tuple[WorkflowOutputBindingState, ...] = ()
    transitions: tuple[TransitionState, ...] = ()


@dataclass(frozen=True, slots=True)
class WaitCorrelationState:
    event_path: tuple[str, ...]
    source: WorkflowValueSourceState


@dataclass(frozen=True, slots=True)
class ForkStepState:
    join: WorkflowStepRefState
    kind: Literal["fork"] = "fork"


@dataclass(frozen=True, slots=True)
class JoinBindingState:
    branch: WorkflowStepRefState
    target: int
    source: WorkflowValueSourceState


@dataclass(frozen=True, slots=True)
class JoinStepState:
    fork: WorkflowStepRefState
    mode: Literal["all", "first-success"]
    outputs: tuple[ValuePortState, ...] = ()
    bindings: tuple[JoinBindingState, ...] = ()
    kind: Literal["join"] = "join"
