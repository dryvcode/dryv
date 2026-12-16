"""Orchestration: workflows, steps, explicit value flow, and transitions."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Literal

from dryv.author.contracts import (
    DeclRef,
    EventPayloadSourceState,
    ForkStepState,
    JoinBindingState,
    JoinStepState,
    NestedWorkflowStepState,
    NoteState,
    OperationStepState,
    StepCompensationState,
    StepInputBindingState,
    StepOutputSourceState,
    StepState,
    TransitionState,
    ValuePortState,
    WaitCorrelationState,
    WaitStepState,
    WorkflowInputSourceState,
    WorkflowOutputBindingState,
    WorkflowPortRefState,
    WorkflowRole,
    WorkflowState,
    WorkflowStepRefState,
    WorkflowValueSourceState,
)
from dryv.author.modules.behavior.behavior import DurationInput, PortInput, _duration, port_states
from dryv.author.modules.foundation.core import (
    AuthoringError,
    Declaration,
    MetadataMixin,
    Ref,
    as_decl_ref,
    require_text,
)


class WorkflowValueSource:
    """A deferred value-flow source; resolved when the owning workflow snapshots."""

    def __init__(self, resolve: Callable[[], WorkflowValueSourceState]) -> None:
        self._resolve = resolve

    def at(self, *path: str) -> WorkflowValueSource:
        return WorkflowValueSource(
            lambda: replace(self.to_state(), path=(*(self.to_state().path or ()), *path))
        )

    def to_state(self) -> WorkflowValueSourceState:
        return self._resolve()


class WorkflowStep:
    def __init__(self) -> None:
        self._workflow: WorkflowDeclaration | None = None
        self._name: str | None = None

    def attach(self, workflow: WorkflowDeclaration, name: str) -> None:
        if self._workflow is not None:
            raise AuthoringError("workflow step is already attached")
        self._workflow = workflow
        self._name = name

    def ref_state(self) -> WorkflowStepRefState:
        if self._workflow is None or self._name is None:
            raise AuthoringError("workflow step must be attached before it can be referenced")
        return WorkflowStepRefState(self._workflow.ref(), self._name)

    def to_state(self) -> StepState:
        raise NotImplementedError


class CompensationDeclaration:
    def __init__(self, operation: Ref) -> None:
        self.operation = as_decl_ref(operation, frozenset({"operation"}), "compensation")
        self.bindings: list[tuple[int, WorkflowValueSource]] = []

    def input(self, index: int, source: WorkflowValueSource) -> CompensationDeclaration:
        self.bindings.append((index, source))
        return self

    def to_state(self) -> StepCompensationState:
        return StepCompensationState(
            self.operation,
            tuple(
                StepInputBindingState(index, source.to_state()) for index, source in self.bindings
            ),
        )


class _InvokingStep(WorkflowStep):
    def __init__(self) -> None:
        super().__init__()
        self._compensation: CompensationDeclaration | None = None
        self._inputs: list[tuple[int, WorkflowValueSource]] = []

    def compensate(self, operation: Ref) -> CompensationDeclaration:
        if self._compensation is not None:
            raise ValueError("Compensation already declared")
        self._compensation = CompensationDeclaration(operation)
        return self._compensation

    def input(self, index: int, source: WorkflowValueSource) -> _InvokingStep:
        self._inputs.append((index, source))
        return self

    def output(self, index: int) -> WorkflowValueSource:
        return WorkflowValueSource(lambda: StepOutputSourceState(self.ref_state(), index))

    def _input_states(self) -> tuple[StepInputBindingState, ...]:
        return tuple(
            StepInputBindingState(target, source.to_state()) for target, source in self._inputs
        )


class OperationStep(_InvokingStep):
    def __init__(self, operation: Ref) -> None:
        super().__init__()
        self._operation = as_decl_ref(operation, frozenset({"operation"}), "operation step")

    def to_state(self) -> OperationStepState:
        return OperationStepState(
            self._operation,
            self._input_states(),
            compensation=None if self._compensation is None else self._compensation.to_state(),
        )


class NestedWorkflowStep(_InvokingStep):
    def __init__(self, workflow: Ref) -> None:
        super().__init__()
        self._workflow_ref = as_decl_ref(workflow, frozenset({"workflow"}), "workflow step")

    def to_state(self) -> NestedWorkflowStepState:
        return NestedWorkflowStepState(
            self._workflow_ref,
            self._input_states(),
            compensation=None if self._compensation is None else self._compensation.to_state(),
        )


class WaitStep(WorkflowStep):
    def __init__(self, event: Ref, timeout: DurationInput | None) -> None:
        super().__init__()
        self._correlations: list[tuple[tuple[str, ...], WorkflowValueSource]] = []
        self._event = as_decl_ref(event, frozenset({"event"}), "wait event")
        self._timeout = None if timeout is None else _duration(timeout, "wait timeout")

    def correlate(self, event_path: tuple[str, ...], source: WorkflowValueSource) -> WaitStep:
        self._correlations.append((event_path, source))
        return self

    def payload(self) -> WorkflowValueSource:
        return WorkflowValueSource(lambda: EventPayloadSourceState(self.ref_state()))

    def to_state(self) -> WaitStepState:
        return WaitStepState(
            event=self._event,
            timeout=self._timeout,
            correlation=tuple(
                WaitCorrelationState(path, source.to_state()) for path, source in self._correlations
            )
            or None,
        )


def operation_step(operation: Ref) -> OperationStep:
    return OperationStep(operation)


def workflow_step(workflow: Ref) -> NestedWorkflowStep:
    return NestedWorkflowStep(workflow)


def wait_for(event: Ref, timeout: DurationInput | None = None) -> WaitStep:
    return WaitStep(event, timeout)


class WorkflowDeclaration(Declaration, MetadataMixin):
    def __init__(self) -> None:
        super().__init__("workflow")
        self._role: WorkflowRole | None = None
        self._description: str | None = None
        self._inputs: tuple[ValuePortState, ...] = ()
        self._outputs: tuple[ValuePortState, ...] = ()
        self._output_bindings: list[tuple[int, WorkflowValueSource]] = []
        self._on_failure: Literal["park", "compensate"] | None = None
        self._on_cancel: Literal["cancel", "compensate"] | None = None
        self._on_race_loss: Literal["retain", "compensate"] | None = None
        self._steps: dict[str, WorkflowStep] = {}
        self._start: str | None = None
        self._transitions: list[TransitionState] = []
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []

    def description(self, value: str) -> WorkflowDeclaration:
        self._description = require_text(value, "workflow description")
        return self

    def inputs(self, *values: PortInput, **named: Ref) -> WorkflowDeclaration:
        """Ordered inputs; name them with ``port(...)`` or keyword arguments."""

        self._inputs = port_states(values, named, "workflow input")
        return self

    def outputs(self, *values: PortInput, **named: Ref) -> WorkflowDeclaration:
        """Ordered outputs; name them with ``port(...)`` or keyword arguments."""

        self._outputs = port_states(values, named, "workflow output")
        return self

    def input(self, index: int) -> WorkflowValueSource:
        return WorkflowValueSource(
            lambda: WorkflowInputSourceState(WorkflowPortRefState(self.ref(), "input", index))
        )

    def bind_output(self, index: int, source: WorkflowValueSource) -> WorkflowDeclaration:
        self._output_bindings.append((index, source))
        return self

    def steps(self, values: Mapping[str, WorkflowStep]) -> WorkflowDeclaration:
        for name, step in values.items():
            step.attach(self, require_text(name, "workflow step name"))
        self._steps = dict(values)
        return self

    def start(self, name: str) -> WorkflowDeclaration:
        self._start = require_text(name, "workflow start step")
        return self

    def transition(self, from_: str, to: str, when: Ref | None = None) -> WorkflowDeclaration:
        self._transitions.append(
            TransitionState(
                from_=self._step_ref(from_),
                to=self._step_ref(to),
                when=None
                if when is None
                else as_decl_ref(when, frozenset({"policy"}), "transition policy"),
            )
        )
        return self

    def on_failure(self, value: Literal["park", "compensate"]) -> WorkflowDeclaration:
        self._on_failure = value
        return self

    def on_cancel(self, value: Literal["cancel", "compensate"]) -> WorkflowDeclaration:
        self._on_cancel = value
        return self

    def on_race_loss(self, value: Literal["retain", "compensate"]) -> WorkflowDeclaration:
        self._on_race_loss = value
        return self

    def _step_ref(self, name: str) -> WorkflowStepRefState:
        return WorkflowStepRefState(self.ref(), name)

    def role(self, value: WorkflowRole) -> WorkflowDeclaration:
        self._role = value
        return self

    def to_state(self) -> WorkflowState:
        if self._start is None:
            raise AuthoringError("workflow requires .start(...)")
        target: DeclRef = self.ref()
        return WorkflowState(
            on_failure=self._on_failure,
            on_cancel=self._on_cancel,
            on_race_loss=self._on_race_loss,
            role=self._role,
            start=self._step_ref(self._start),
            steps={name: step.to_state() for name, step in sorted(self._steps.items())},
            group=self._owner_group(),
            feature=self._owner_feature(),
            tags=self._metadata_tags(),
            roles=self._metadata_roles(),
            notes=self._metadata_explanations(),
            description=self._description,
            inputs=self._inputs,
            outputs=self._outputs,
            output_bindings=tuple(
                WorkflowOutputBindingState(
                    WorkflowPortRefState(target, "output", index), source.to_state()
                )
                for index, source in self._output_bindings
            ),
            transitions=tuple(self._transitions),
        )


def workflow() -> WorkflowDeclaration:
    return WorkflowDeclaration()


class ForkStep(WorkflowStep):
    def __init__(self, join: str) -> None:
        super().__init__()
        self._join = join

    def to_state(self) -> ForkStepState:
        return ForkStepState(replace(self.ref_state(), step=self._join))


class JoinStep(WorkflowStep):
    def __init__(self, fork: str, mode: Literal["all", "first-success"]) -> None:
        super().__init__()
        self._fork = fork
        self._mode: Literal["all", "first-success"] = mode
        self._outputs: tuple[ValuePortState, ...] = ()
        self._bindings: list[tuple[str, int, WorkflowValueSource]] = []

    def outputs(self, *values: PortInput, **named: Ref) -> JoinStep:
        self._outputs = port_states(values, named, "join output")
        return self

    def bind_output(self, branch: str, target: int, source: WorkflowValueSource) -> JoinStep:
        self._bindings.append((branch, target, source))
        return self

    def output(self, index: int) -> WorkflowValueSource:
        return WorkflowValueSource(lambda: StepOutputSourceState(self.ref_state(), index))

    def to_state(self) -> JoinStepState:
        return JoinStepState(
            replace(self.ref_state(), step=self._fork),
            self._mode,
            self._outputs,
            tuple(
                JoinBindingState(replace(self.ref_state(), step=branch), target, source.to_state())
                for branch, target, source in self._bindings
            ),
        )


def fork_step(join: str) -> ForkStep:
    return ForkStep(join)


def join_step(fork: str, mode: Literal["all", "first-success"]) -> JoinStep:
    return JoinStep(fork, mode)
