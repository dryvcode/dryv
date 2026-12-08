"""Workflow contracts with typed ports and deferred, ownership-checked value flow."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, Literal, Self, TypeVar, cast, overload

import dryv.author as author
from dryv.author.orchestration import (
    JoinStep,
    NestedWorkflowStep,
    OperationStep,
    WaitStep,
    WorkflowStep,
    WorkflowValueSource,
)
from dryv.author.state import DeclRef, ExplanationKind, WorkflowRole, WorkflowState

from .contexts import Context
from .contracts import Policy
from .event import Event
from .foundation import Field, Property, PropertyInfo, Schema, schema_ref
from .operations import InputField, InputPort, Operation, OutputPort, ValueOutput

T = TypeVar("T")
R = TypeVar("R")
S = TypeVar("S", bound=Schema)
C = TypeVar("C", bound=Context)
P = TypeVar("P")
Q = TypeVar("Q")


class Ports:
    def __init_subclass__(cls) -> None:
        if cls.__bases__ != (Ports,):
            raise author.AuthoringError("Workflow ports require a direct Ports subclass")

    def __new__(cls) -> Self:
        raise TypeError("Workflow ports are declarations")


class PortInfo:
    owner: type[Ports] | None = None
    name = ""

    def reference(self) -> author.Ref:
        raise NotImplementedError


class Port(PortInfo, Generic[T]):
    @overload
    def __init__(self: Port[S], value: type[S]) -> None: ...

    @overload
    def __init__(self, value: Property[T]) -> None: ...

    def __init__(self, value: type[Schema] | Property[T]) -> None:
        self.value = value

    def __set_name__(self, owner: type[Ports], name: str) -> None:
        if self.owner is not None:
            raise author.AuthoringError("Workflow port cannot be reused")
        self.owner, self.name = owner, name

    def reference(self) -> author.Ref:
        return self.value.ref if isinstance(self.value, PropertyInfo) else schema_ref(self.value)


def ports(value: type[Ports] | None) -> tuple[PortInfo, ...]:
    return (
        ()
        if value is None
        else tuple(item for item in vars(value).values() if isinstance(item, PortInfo))
    )


@dataclass(frozen=True)
class Lowering:
    owner: Workflow
    raw: author.WorkflowDeclaration
    steps: dict[Step, WorkflowStep]


@dataclass(frozen=True)
class FlowValue(Generic[T]):
    resolve: Callable[[Lowering], WorkflowValueSource]
    schema: type[Schema] | None = None
    target: Callable[[], DeclRef] | None = None

    def field(self: FlowValue[S], value: Field[R]) -> FlowValue[R]:
        owner = value.owner
        if owner is None:
            raise author.AuthoringError("Workflow value fields must have an owner")
        if self.schema is not None and self.schema is not value.owner:
            raise author.AuthoringError("Workflow value field belongs to another schema")

        def resolve(context: Lowering) -> WorkflowValueSource:
            expected = (
                schema_ref(self.schema).ref()
                if self.schema is not None
                else None
                if self.target is None
                else self.target()
            )
            if expected is None or expected != schema_ref(owner).ref():
                raise author.AuthoringError("Workflow nested field belongs to another value type")
            return self.resolve(context).at(value.name)

        def target() -> DeclRef:
            reference = value.spec.to_state().ref
            if reference is None:
                raise author.AuthoringError("Workflow field has no referenced value type")
            return reference

        return FlowValue(resolve, target=target)


class Step:
    def __init__(self) -> None:
        self.owner: Workflow | None = None
        self.name = ""

    def build(self, context: Lowering) -> WorkflowStep:
        raise NotImplementedError

    def configure(self, context: Lowering) -> None:
        pass

    def require(self, context: Lowering) -> None:
        if self.owner is not context.owner or self not in context.steps:
            raise author.AuthoringError("Workflow value belongs to another workflow")


class Call(Step):
    def __init__(self, operation: Operation[P, Q]) -> None:
        super().__init__()
        self.operation = operation.raw
        self.bindings: dict[int, FlowValue[object]] = {}
        self.compensation: Call | None = None
        self.compensation_owner: Step | None = None

    @overload
    def input(self, target: InputPort[S], source: FlowValue[S]) -> Self: ...

    @overload
    def input(self, target: InputField[T], source: FlowValue[T]) -> Self: ...

    def input(
        self, target: InputPort[S] | InputField[T], source: FlowValue[S] | FlowValue[T]
    ) -> Self:
        reference = target.ref if isinstance(target, InputPort) else target.port
        if reference.operation != self.operation.ref() or reference.field is not None:
            raise author.AuthoringError(
                "Workflow input requires a whole schema or field port from its operation"
            )
        if reference.index in self.bindings:
            raise author.AuthoringError("Duplicate workflow call input binding")
        self.bindings[reference.index] = cast(FlowValue[object], source)
        return self

    @overload
    def output(self, source: OutputPort[S]) -> FlowValue[S]: ...

    @overload
    def output(self, source: ValueOutput[T]) -> FlowValue[T]: ...

    def output(self, source: OutputPort[S] | ValueOutput[T]) -> FlowValue[S] | FlowValue[T]:
        if source.ref.operation != self.operation.ref():
            raise author.AuthoringError("Workflow output belongs to another operation")
        schema = (
            source.schema
            if isinstance(source, OutputPort) and isinstance(source.schema, type)
            else None
        )

        def resolve(context: Lowering) -> WorkflowValueSource:
            self.require(context)
            raw = context.steps[self]
            if not isinstance(raw, OperationStep):
                raise author.AuthoringError("Expected an operation step")
            return raw.output(source.ref.index)

        return FlowValue(resolve, schema)

    def compensate(self, value: Call) -> Self:
        if value is self or value.owner is not None or value.compensation_owner is not None:
            raise author.AuthoringError("Compensation requires a dedicated unattached call")
        if self.compensation is not None:
            raise author.AuthoringError("Compensation is already configured")
        value.compensation_owner = self
        self.compensation = value
        return self

    def build(self, context: Lowering) -> WorkflowStep:
        return author.operation_step(author.OperationRef(self.operation))

    def configure(self, context: Lowering) -> None:
        raw = context.steps[self]
        if not isinstance(raw, OperationStep):
            raise author.AuthoringError("Expected operation step")
        expected = set(range(len(self.operation.to_state().inputs)))
        if set(self.bindings) != expected:
            raise author.AuthoringError("Workflow call must bind every input port")
        for index, source in self.bindings.items():
            raw.input(index, source.resolve(context))
        if self.compensation is not None:
            compensation = self.compensation
            if compensation.owner is not None or compensation.compensation is not None:
                raise author.AuthoringError("Compensation must be a dedicated operation call")
            if set(compensation.bindings) != set(
                range(len(compensation.operation.to_state().inputs))
            ):
                raise author.AuthoringError("Compensation must bind every input port")
            binding = raw.compensate(author.OperationRef(compensation.operation))
            for index, source in compensation.bindings.items():
                binding.input(index, source.resolve(context))


class Wait(Step, Generic[T]):
    def __init__(self, event: Event[T], *, timeout: int | None = None) -> None:
        super().__init__()
        self.event, self.timeout = event, timeout
        self.correlations: dict[str, FlowValue[object]] = {}

    def match(self: Wait[S], field: Field[R], source: FlowValue[R]) -> Wait[S]:
        payload = self.event.raw.to_state().payload
        if field.owner is None or payload != schema_ref(field.owner).ref():
            raise author.AuthoringError("Wait correlation field belongs to another event payload")
        if field.name in self.correlations:
            raise author.AuthoringError("Duplicate event correlation")
        self.correlations[field.name] = cast(FlowValue[object], source)
        return self

    def payload(self) -> FlowValue[T]:
        def resolve(context: Lowering) -> WorkflowValueSource:
            self.require(context)
            raw = context.steps[self]
            if not isinstance(raw, WaitStep):
                raise author.AuthoringError("Expected a wait step")
            return raw.payload()

        return FlowValue(resolve, self.event.schema)

    def build(self, context: Lowering) -> WorkflowStep:
        return author.wait_for(self.event.reference(), self.timeout)

    def configure(self, context: Lowering) -> None:
        raw = context.steps[self]
        if not isinstance(raw, WaitStep):
            raise author.AuthoringError("Expected wait step")
        for name, source in self.correlations.items():
            raw.correlate((name,), source.resolve(context))


class Nested(Step):
    def __init__(self, workflow: Workflow) -> None:
        super().__init__()
        self.workflow = workflow
        self.bindings: dict[int, FlowValue[object]] = {}

    def input(self, target: Port[T], source: FlowValue[T]) -> Self:
        if target.owner is not self.workflow.inputs or target.owner is None:
            raise author.AuthoringError("Nested input belongs to another workflow")
        index = ports(self.workflow.inputs).index(target)
        if index in self.bindings:
            raise author.AuthoringError("Duplicate nested input binding")
        self.bindings[index] = cast(FlowValue[object], source)
        return self

    def output(self, source: Port[T]) -> FlowValue[T]:
        if source.owner is not self.workflow.outputs or source.owner is None:
            raise author.AuthoringError("Nested output belongs to another workflow")
        index = ports(self.workflow.outputs).index(source)

        def resolve(context: Lowering) -> WorkflowValueSource:
            self.require(context)
            raw = context.steps[self]
            if not isinstance(raw, NestedWorkflowStep):
                raise author.AuthoringError("Expected nested workflow step")
            return raw.output(index)

        return FlowValue(resolve, source.value if isinstance(source.value, type) else None)

    def build(self, context: Lowering) -> WorkflowStep:
        return author.workflow_step(self.workflow.reference())

    def configure(self, context: Lowering) -> None:
        raw = context.steps[self]
        if not isinstance(raw, NestedWorkflowStep):
            raise author.AuthoringError("Expected nested workflow step")
        if set(self.bindings) != set(range(len(ports(self.workflow.inputs)))):
            raise author.AuthoringError("Nested workflow must bind every input")
        for index, source in self.bindings.items():
            raw.input(index, source.resolve(context))


class Join(Step):
    def __init__(
        self, *, mode: Literal["all", "first-success"], outputs: type[Ports] | None = None
    ) -> None:
        super().__init__()
        self.fork: Fork | None = None
        self.mode: Literal["all", "first-success"] = mode
        self.outputs = outputs
        self.bindings: list[tuple[Step, int, FlowValue[object]]] = []

    def bind(self, branch: Step, target: Port[T], source: FlowValue[T]) -> Self:
        if target.owner is not self.outputs or target.owner is None:
            raise author.AuthoringError("Join output belongs to another declaration")
        index = ports(self.outputs).index(target)
        if any(existing is branch and port == index for existing, port, _ in self.bindings):
            raise author.AuthoringError("Duplicate join branch output")
        self.bindings.append((branch, index, cast(FlowValue[object], source)))
        return self

    def output(self, source: Port[T]) -> FlowValue[T]:
        if source.owner is not self.outputs or source.owner is None:
            raise author.AuthoringError("Join output belongs to another declaration")
        index = ports(self.outputs).index(source)

        def resolve(context: Lowering) -> WorkflowValueSource:
            self.require(context)
            raw = context.steps[self]
            if not isinstance(raw, JoinStep):
                raise author.AuthoringError("Expected join step")
            return raw.output(index)

        return FlowValue(resolve, source.value if isinstance(source.value, type) else None)

    def build(self, context: Lowering) -> WorkflowStep:
        if self.fork is None or self.fork.owner is not context.owner:
            raise author.AuthoringError("Join needs a local paired fork")
        raw = author.join_step(self.fork.name, self.mode)
        raw.outputs(**{item.name: item.reference() for item in ports(self.outputs)})
        return raw

    def configure(self, context: Lowering) -> None:
        raw = context.steps[self]
        if not isinstance(raw, JoinStep):
            raise author.AuthoringError("Expected join step")
        for branch, index, source in self.bindings:
            branch.require(context)
            raw.bind_output(branch.name, index, source.resolve(context))


class Fork(Step):
    def __init__(self, join: Join) -> None:
        super().__init__()
        if join.fork is not None:
            raise author.AuthoringError("Join already has a paired fork")
        self.join = join
        join.fork = self

    def build(self, context: Lowering) -> WorkflowStep:
        if self.join.owner is not context.owner:
            raise author.AuthoringError("Fork needs a local paired join")
        return author.fork_step(self.join.name)


class Workflow:
    def __init__(
        self, *, inputs: type[Ports] | None = None, outputs: type[Ports] | None = None
    ) -> None:
        self.inputs, self.outputs = inputs, outputs
        self.steps: list[Step] = []
        self.start_step: Step | None = None
        self.transitions: list[tuple[Step, Step, Policy[Context] | None]] = []
        self.bindings: dict[int, FlowValue[object]] = {}
        self.failure: Literal["park", "compensate"] | None = None
        self.cancel: Literal["cancel", "compensate"] | None = None
        self.race: Literal["retain", "compensate"] | None = None
        self.raw = WorkflowDeclaration(self)
        self.ref: author.Ref | None = None

    def input(self, port: Port[T]) -> FlowValue[T]:
        if port.owner is not self.inputs or port.owner is None:
            raise author.AuthoringError("Workflow input belongs to another declaration")
        index = ports(self.inputs).index(port)

        def resolve(context: Lowering) -> WorkflowValueSource:
            if context.owner is not self:
                raise author.AuthoringError("Input belongs to another workflow")
            return context.raw.input(index)

        return FlowValue(resolve, port.value if isinstance(port.value, type) else None)

    def output(self, port: Port[T], source: FlowValue[T]) -> Self:
        if port.owner is not self.outputs or port.owner is None:
            raise author.AuthoringError("Workflow output belongs to another declaration")
        index = ports(self.outputs).index(port)
        if index in self.bindings:
            raise author.AuthoringError("Duplicate workflow output binding")
        self.bindings[index] = cast(FlowValue[object], source)
        return self

    def step(self, name: str, value: Step) -> Self:
        if isinstance(value, Call) and value.compensation_owner is not None:
            raise author.AuthoringError("A compensation call cannot be attached as a workflow step")
        if value.owner is not None or not name or any(step.name == name for step in self.steps):
            raise author.AuthoringError("Workflow step reused or duplicate/empty step name")
        value.owner, value.name = self, name
        self.steps.append(value)
        return self

    def start(self, step: Step) -> Self:
        self.start_step = step
        return self

    def transition(self, source: Step, target: Step, *, when: Policy[C] | None = None) -> Self:
        self.transitions.append((source, target, when))
        return self

    def on_failure(self, value: Literal["park", "compensate"]) -> Self:
        self.failure = value
        return self

    def on_cancel(self, value: Literal["cancel", "compensate"]) -> Self:
        self.cancel = value
        return self

    def on_race_loss(self, value: Literal["retain", "compensate"]) -> Self:
        self.race = value
        return self

    def description(self, value: str) -> Self:
        self.raw.description(value)
        return self

    def role(self, value: WorkflowRole) -> Self:
        self.raw.role(value)
        return self

    def tags(self, *values: str) -> Self:
        self.raw.tags(*values)
        return self

    def explain(self, kind: ExplanationKind, text: str) -> Self:
        self.raw.explain(kind, text)
        return self

    def reference(self) -> author.Ref:
        if self.ref is None:
            raise author.AuthoringError("Workflow must be registered")
        return self.ref


class WorkflowDeclaration(author.WorkflowDeclaration):
    def __init__(self, authored: Workflow) -> None:
        super().__init__()
        self.authored = authored

    def to_state(self) -> WorkflowState:
        flow = self.authored
        if flow.start_step is None or flow.start_step.owner is not flow:
            raise author.AuthoringError("Workflow needs a local start step")
        if set(flow.bindings) != set(range(len(ports(flow.outputs)))):
            raise author.AuthoringError("Workflow must bind every output port")
        # The adapter clones the registration identity only; build results never survive snapshots.
        raw = author.workflow()
        raw.identity = self.identity
        raw._group = self._group
        raw._feature = self._feature
        raw._role = self._role
        raw._description = self._description
        raw._tags = self._tags
        raw._explanations = list(self._explanations)
        raw.inputs(**{item.name: item.reference() for item in ports(flow.inputs)})
        raw.outputs(**{item.name: item.reference() for item in ports(flow.outputs)})
        steps: dict[Step, WorkflowStep] = {}
        context = Lowering(flow, raw, steps)
        for step in flow.steps:
            steps[step] = step.build(context)
        raw.steps({step.name: value for step, value in steps.items()})
        for step in flow.steps:
            step.configure(context)
        raw.start(flow.start_step.name)
        for source, target, policy in flow.transitions:
            if source.owner is not flow or target.owner is not flow:
                raise author.AuthoringError("Transition step belongs to another workflow")
            raw.transition(source.name, target.name, None if policy is None else policy.ref)
        for index, binding in flow.bindings.items():
            raw.bind_output(index, binding.resolve(context))
        if flow.failure is not None:
            raw.on_failure(flow.failure)
        if flow.cancel is not None:
            raw.on_cancel(flow.cancel)
        if flow.race is not None:
            raw.on_race_loss(flow.race)
        return raw.to_state()


__all__ = [
    "Call",
    "FlowValue",
    "Fork",
    "Join",
    "Nested",
    "Port",
    "Ports",
    "Step",
    "Wait",
    "Workflow",
]
