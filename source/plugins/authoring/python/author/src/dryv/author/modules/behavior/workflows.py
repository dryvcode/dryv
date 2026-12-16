"""Workflow contracts with typed ports and deferred, ownership-checked value flow."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Generic, Literal, Self, TypeVar, cast, overload

from dryv.author.contracts import EventPayloadSourceState, WorkflowRole, WorkflowState
from dryv.author.contracts.foundation.metadata import KindChoice
from dryv.author.modules.behavior.behavior import DurationInput
from dryv.author.modules.behavior.events import Event
from dryv.author.modules.behavior.handles import Policy
from dryv.author.modules.behavior.operations import (
    ArrayOutput,
    InputField,
    InputPort,
    Operation,
    OutputPort,
    ValueOutput,
)
from dryv.author.modules.behavior.orchestration import (
    JoinStep,
    NestedWorkflowStep,
    OperationStep,
    WaitStep,
    WorkflowStep,
    WorkflowValueSource,
    fork_step,
    join_step,
    operation_step,
    wait_for,
    workflow,
    workflow_step,
)
from dryv.author.modules.behavior.orchestration import WorkflowDeclaration as _WorkflowDeclaration
from dryv.author.modules.foundation.contexts import Context
from dryv.author.modules.foundation.core import AuthoringError, OperationRef, Ref
from dryv.author.modules.foundation.metadata import explanation_kind
from dryv.author.modules.foundation.property import Property
from dryv.author.modules.foundation.values import PropertyInfo
from dryv.author.modules.schema.collections import ArrayElement, array_element, require_element
from dryv.author.modules.schema.fields import (
    Field,
    FieldInfo,
    ProjectionSchema,
    Schema,
    field_shape,
    schema_ref,
)

if TYPE_CHECKING:
    from dryv.author.modules.behavior.workflow_steps import Flow

T = TypeVar("T")
ValueType = TypeVar("ValueType", covariant=True)
R = TypeVar("R")
S = TypeVar("S", bound=Schema)
Prefix = TypeVar("Prefix", bound=Schema)
C = TypeVar("C", bound=Context)
P = TypeVar("P")
Q = TypeVar("Q")


class Ports:
    def __init_subclass__(cls) -> None:
        if cls.__bases__ != (Ports,):
            raise AuthoringError("Workflow ports require a direct Ports subclass")

    def __new__(cls) -> Self:
        raise TypeError("Workflow ports are declarations")


class PortInfo:
    owner: type[Ports] | None = None
    name = ""

    def reference(self) -> Ref:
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
            raise AuthoringError("Workflow port cannot be reused")
        self.owner, self.name = owner, name

    def reference(self) -> Ref:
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
    raw: _WorkflowDeclaration
    steps: dict[Step, WorkflowStep]


@dataclass(frozen=True, init=False)
class FlowValue(Generic[ValueType]):
    resolve: Callable[[Lowering], WorkflowValueSource]
    schema: type[Schema] | ProjectionSchema | None = None
    _element: ArrayElement | None = None

    def __init__(self) -> None:
        raise TypeError("Obtain workflow values from typed workflow, step or event ports")

    def __bool__(self) -> bool:
        raise TypeError("Symbolic workflow values cannot drive Python control flow")

    @classmethod
    def _of(
        cls,
        resolve: Callable[[Lowering], WorkflowValueSource],
        schema: type[Schema] | ProjectionSchema | None = None,
        *,
        element: ArrayElement | None = None,
    ) -> Self:
        instance = object.__new__(cls)
        object.__setattr__(instance, "resolve", resolve)
        object.__setattr__(instance, "schema", schema)
        object.__setattr__(instance, "_element", element)
        return instance

    def item(self: FlowValue[list[T]], index: int) -> FlowValue[T]:
        element = require_element(self._element, index)

        def resolve(context: Lowering) -> WorkflowValueSource:
            return self.resolve(context).at(str(index))

        return FlowValue._of(resolve, element.shape)

    def field(self: FlowValue[Schema], value: Field[R]) -> FlowValue[R]:
        if self.schema is None:
            raise AuthoringError("Workflow paths require a present named object")
        if isinstance(self.schema, ProjectionSchema):
            raise AuthoringError("Builder projection workflow values do not expose inferred fields")
        if value.owner not in self.schema.__mro__:
            raise AuthoringError("Workflow value field belongs to another schema")

        def resolve(context: Lowering) -> WorkflowValueSource:
            return self.resolve(context).at(value.name)

        return FlowValue._of(resolve, field_shape(value), element=array_element(value))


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
            raise AuthoringError("Workflow value belongs to another workflow")


class _CompensatedStep(Step):
    def __init__(self) -> None:
        super().__init__()
        self.compensation: Call | None = None

    def compensate(self, value: Call) -> Self:
        if (
            not isinstance(value, Call)
            or value is self
            or value.owner is not None
            or value.compensation_owner is not None
        ):
            raise AuthoringError("Compensation requires a dedicated unattached call")
        if self.compensation is not None:
            raise AuthoringError("Compensation is already configured")
        value.compensation_owner = self
        self.compensation = value
        return self

    def _configure_compensation(
        self, raw: OperationStep | NestedWorkflowStep, context: Lowering
    ) -> None:
        if self.compensation is not None:
            compensation = self.compensation
            if (
                compensation.compensation_owner is not self
                or compensation.owner is not None
                or compensation.compensation is not None
            ):
                raise AuthoringError("Compensation must be a dedicated operation call")
            if set(compensation.bindings) != set(
                range(len(compensation.operation.to_state().inputs))
            ):
                raise AuthoringError("Compensation must bind every input port")
            binding = raw.compensate(OperationRef(compensation.operation))
            for index, source in compensation.bindings.items():
                binding.input(index, source.resolve(context))


class Call(_CompensatedStep):
    def __init__(self, operation: Operation[P, Q]) -> None:
        super().__init__()
        self.operation = operation.raw
        self.bindings: dict[int, FlowValue[object]] = {}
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
            raise AuthoringError(
                "Workflow input requires a whole schema or field port from its operation"
            )
        if reference.index in self.bindings:
            raise AuthoringError("Duplicate workflow call input binding")
        self.bindings[reference.index] = cast(FlowValue[object], source)
        return self

    @overload
    def output(self, source: OutputPort[S]) -> FlowValue[S]: ...

    @overload
    def output(self, source: ValueOutput[T]) -> FlowValue[T]: ...

    @overload
    def output(self, source: ArrayOutput[T]) -> FlowValue[list[T]]: ...

    def output(
        self, source: OutputPort[S] | ValueOutput[T] | ArrayOutput[T]
    ) -> FlowValue[S] | FlowValue[T] | FlowValue[list[T]]:
        if source.ref.operation != self.operation.ref():
            raise AuthoringError("Workflow output belongs to another operation")
        schema = (
            source.schema
            if isinstance(source, OutputPort) and isinstance(source.schema, type)
            else source.value._shape
            if isinstance(source, ValueOutput)
            else None
        )

        def resolve(context: Lowering) -> WorkflowValueSource:
            self.require(context)
            raw = context.steps[self]
            if not isinstance(raw, OperationStep):
                raise AuthoringError("Expected an operation step")
            return raw.output(source.ref.index)

        return FlowValue._of(resolve, schema)

    def build(self, context: Lowering) -> WorkflowStep:
        return operation_step(OperationRef(self.operation))

    def configure(self, context: Lowering) -> None:
        raw = context.steps[self]
        if not isinstance(raw, OperationStep):
            raise AuthoringError("Expected operation step")
        expected = set(range(len(self.operation.to_state().inputs)))
        if set(self.bindings) != expected:
            raise AuthoringError("Workflow call must bind every input port")
        for index, source in self.bindings.items():
            raw.input(index, source.resolve(context))
        self._configure_compensation(raw, context)


@dataclass(frozen=True)
class _Correlation:
    field: FieldInfo
    source: FlowValue[object]
    within: FlowValue[Schema] | None


class Wait(Step, Generic[T]):
    def __init__(self, event: Event[T], *, timeout: DurationInput | None = None) -> None:
        super().__init__()
        self.event, self.timeout = event, timeout
        self.correlations: list[_Correlation] = []

    def match(
        self: Wait[S],
        field: Field[R],
        source: FlowValue[R],
        *,
        within: FlowValue[Prefix] | None = None,
    ) -> Wait[S]:
        payload = self.event.schema if within is None else within.schema
        if not isinstance(payload, type) or field.owner not in payload.__mro__:
            raise AuthoringError("Wait correlation field belongs to another event payload")
        if any(
            item.field.name == field.name and item.within is within for item in self.correlations
        ):
            raise AuthoringError("Duplicate event correlation")
        self.correlations.append(_Correlation(field, source, within))
        return self

    def payload(self) -> FlowValue[T]:
        def resolve(context: Lowering) -> WorkflowValueSource:
            self.require(context)
            raw = context.steps[self]
            if not isinstance(raw, WaitStep):
                raise AuthoringError("Expected a wait step")
            return raw.payload()

        return FlowValue._of(resolve, self.event.schema)

    def build(self, context: Lowering) -> WorkflowStep:
        return wait_for(self.event.reference(), self.timeout)

    def configure(self, context: Lowering) -> None:
        raw = context.steps[self]
        if not isinstance(raw, WaitStep):
            raise AuthoringError("Expected wait step")
        paths: set[tuple[str, ...]] = set()
        for item in self.correlations:
            prefix: tuple[str, ...] = ()
            if item.within is not None:
                selected = item.within.resolve(context).to_state()
                if (
                    not isinstance(selected, EventPayloadSourceState)
                    or selected.step != raw.ref_state()
                ):
                    raise AuthoringError(
                        "Correlation path must belong to the receiving wait payload"
                    )
                prefix = selected.path or ()
            path = (*prefix, item.field.name)
            if path in paths:
                raise AuthoringError("Duplicate event correlation")
            paths.add(path)
            raw.correlate(path, item.source.resolve(context))


class Nested(_CompensatedStep):
    def __init__(self, workflow: Workflow) -> None:
        super().__init__()
        self.workflow = workflow
        self.bindings: dict[int, FlowValue[object]] = {}

    def input(self, target: Port[T], source: FlowValue[T]) -> Self:
        if target.owner is not self.workflow.inputs or target.owner is None:
            raise AuthoringError("Nested input belongs to another workflow")
        index = ports(self.workflow.inputs).index(target)
        if index in self.bindings:
            raise AuthoringError("Duplicate nested input binding")
        self.bindings[index] = cast(FlowValue[object], source)
        return self

    def output(self, source: Port[T]) -> FlowValue[T]:
        if source.owner is not self.workflow.outputs or source.owner is None:
            raise AuthoringError("Nested output belongs to another workflow")
        index = ports(self.workflow.outputs).index(source)

        def resolve(context: Lowering) -> WorkflowValueSource:
            self.require(context)
            raw = context.steps[self]
            if not isinstance(raw, NestedWorkflowStep):
                raise AuthoringError("Expected nested workflow step")
            return raw.output(index)

        return FlowValue._of(
            resolve, source.value if isinstance(source.value, type) else source.value._shape
        )

    def build(self, context: Lowering) -> WorkflowStep:
        return workflow_step(self.workflow.reference())

    def configure(self, context: Lowering) -> None:
        raw = context.steps[self]
        if not isinstance(raw, NestedWorkflowStep):
            raise AuthoringError("Expected nested workflow step")
        if set(self.bindings) != set(range(len(ports(self.workflow.inputs)))):
            raise AuthoringError("Nested workflow must bind every input")
        for index, source in self.bindings.items():
            raw.input(index, source.resolve(context))
        self._configure_compensation(raw, context)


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
            raise AuthoringError("Join output belongs to another declaration")
        index = ports(self.outputs).index(target)
        if any(existing is branch and port == index for existing, port, _ in self.bindings):
            raise AuthoringError("Duplicate join branch output")
        self.bindings.append((branch, index, cast(FlowValue[object], source)))
        return self

    def output(self, source: Port[T]) -> FlowValue[T]:
        if source.owner is not self.outputs or source.owner is None:
            raise AuthoringError("Join output belongs to another declaration")
        index = ports(self.outputs).index(source)

        def resolve(context: Lowering) -> WorkflowValueSource:
            self.require(context)
            raw = context.steps[self]
            if not isinstance(raw, JoinStep):
                raise AuthoringError("Expected join step")
            return raw.output(index)

        return FlowValue._of(
            resolve, source.value if isinstance(source.value, type) else source.value._shape
        )

    def build(self, context: Lowering) -> WorkflowStep:
        if self.fork is None or self.fork.owner is not context.owner:
            raise AuthoringError("Join needs a local paired fork")
        raw = join_step(self.fork.name, self.mode)
        raw.outputs(**{item.name: item.reference() for item in ports(self.outputs)})
        return raw

    def configure(self, context: Lowering) -> None:
        raw = context.steps[self]
        if not isinstance(raw, JoinStep):
            raise AuthoringError("Expected join step")
        for branch, index, source in self.bindings:
            branch.require(context)
            raw.bind_output(branch.name, index, source.resolve(context))


class Fork(Step):
    def __init__(self, join: Join) -> None:
        super().__init__()
        if join.fork is not None:
            raise AuthoringError("Join already has a paired fork")
        self.join = join
        join.fork = self

    def build(self, context: Lowering) -> WorkflowStep:
        if self.join.owner is not context.owner:
            raise AuthoringError("Fork needs a local paired join")
        return fork_step(self.join.name)


class Workflow:
    inputs: type[Ports] | None = None
    outputs: type[Ports] | None = None

    def steps(self, flow: Flow) -> None:
        """Declare the sequence of calls and waits for a decorated workflow."""
        raise AuthoringError("A workflow class must define steps")

    def __init__(
        self, *, inputs: type[Ports] | None = None, outputs: type[Ports] | None = None
    ) -> None:
        if inputs is not None:
            self.inputs = inputs
        if outputs is not None:
            self.outputs = outputs
        self._steps: list[Step] = []
        self.start_step: Step | None = None
        self.transitions: list[tuple[Step, Step, Policy[Context] | None]] = []
        self.bindings: dict[int, FlowValue[object]] = {}
        self.failure: Literal["park", "compensate"] | None = None
        self.cancel: Literal["cancel", "compensate"] | None = None
        self.race: Literal["retain", "compensate"] | None = None
        self.raw = WorkflowDeclaration(self)
        self.ref: Ref | None = None

    def on(self, *events: Event[T]) -> Self:
        """Start this workflow in reaction to these events."""
        for item in events:
            item.raw.listen(self.reference())
        return self

    def input(self, port: Port[T]) -> FlowValue[T]:
        if port.owner is not self.inputs or port.owner is None:
            raise AuthoringError("Workflow input belongs to another declaration")
        index = ports(self.inputs).index(port)

        def resolve(context: Lowering) -> WorkflowValueSource:
            if context.owner is not self:
                raise AuthoringError("Input belongs to another workflow")
            return context.raw.input(index)

        return FlowValue._of(
            resolve, port.value if isinstance(port.value, type) else port.value._shape
        )

    def output(self, port: Port[T], source: FlowValue[T]) -> Self:
        if port.owner is not self.outputs or port.owner is None:
            raise AuthoringError("Workflow output belongs to another declaration")
        index = ports(self.outputs).index(port)
        if index in self.bindings:
            raise AuthoringError("Duplicate workflow output binding")
        self.bindings[index] = cast(FlowValue[object], source)
        return self

    def step(self, name: str, value: Step) -> Self:
        if isinstance(value, Call) and value.compensation_owner is not None:
            raise AuthoringError("A compensation call cannot be attached as a workflow step")
        if value.owner is not None or not name or any(step.name == name for step in self._steps):
            raise AuthoringError("Workflow step reused or duplicate/empty step name")
        value.owner, value.name = self, name
        self._steps.append(value)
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

    def roles(self, *values: str) -> Self:
        self.raw.roles(*values)
        return self

    def notes(self, kind: KindChoice, text: str) -> Self:
        self.raw.notes(explanation_kind(kind), text)
        return self

    def reference(self) -> Ref:
        if self.ref is None:
            raise AuthoringError("Workflow must be registered")
        return self.ref


class WorkflowDeclaration(_WorkflowDeclaration):
    def __init__(self, authored: Workflow) -> None:
        super().__init__()
        self.authored = authored

    def to_state(self) -> WorkflowState:
        flow = self.authored
        if flow.start_step is None or flow.start_step.owner is not flow:
            raise AuthoringError("Workflow needs a local start step")
        if set(flow.bindings) != set(range(len(ports(flow.outputs)))):
            raise AuthoringError("Workflow must bind every output port")
        # The adapter clones the registration identity only; build results never survive snapshots.
        raw = workflow()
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
        for step in flow._steps:
            steps[step] = step.build(context)
        raw.steps({step.name: value for step, value in steps.items()})
        for step in flow._steps:
            step.configure(context)
        raw.start(flow.start_step.name)
        for source, target, policy in flow.transitions:
            if source.owner is not flow or target.owner is not flow:
                raise AuthoringError("Transition step belongs to another workflow")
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
