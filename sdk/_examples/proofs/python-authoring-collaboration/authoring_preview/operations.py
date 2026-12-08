"""Operation meaning, typed directional ports, and explicit effect promises."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Generic, Literal, Self, TypeVar, cast, overload

import dryv_author as author
from dryv_author.state import (
    ExplanationKind,
    IdempotencyState,
    OperationEffectsState,
    OperationPortRefState,
    OperationState,
    SchemaFieldState,
    StoreReferenceState,
    ValuePortState,
)

from .contexts import Context, ScalarSlot
from .contracts import Expression, Failure, Policy, ReadHandle, TransactionHandle
from .foundation import (
    Field,
    FieldInfo,
    Input,
    ProjectionSchema,
    Property,
    Schema,
    local_fields,
    schema_ref,
)
from .stores import Store, current
from .vocabulary import OperationRole, Participation, require_choice

if TYPE_CHECKING:
    from .event import EmissionValue, Event
    from .interfaces import OperationFacets
    from .mutation import DatabaseFailure, FailureProfile, Mutation

InputSchema = TypeVar("InputSchema", bound=Schema)
OutputSchema = TypeVar("OutputSchema", bound=Schema)
T = TypeVar("T")
ContextType = TypeVar("ContextType", bound=Context)
P = TypeVar("P")
Q = TypeVar("Q")


@dataclass(frozen=True)
class InputField(Generic[T]):
    port: OperationPortRefState
    field: FieldInfo


@dataclass(frozen=True)
class InputPort(Generic[InputSchema]):
    schema: type[InputSchema] | ProjectionSchema
    ref: OperationPortRefState

    def field(self, field: Field[T]) -> InputField[T]:
        if field.owner is not self.schema:
            raise author.AuthoringError("Input field belongs to a different schema")
        if isinstance(self.schema, type) and issubclass(self.schema, Input):
            names = tuple(local_fields(self.schema))
            return InputField(replace(self.ref, index=names.index(field.name)), field)
        return InputField(replace(self.ref, field=field.name), field)


@dataclass(frozen=True)
class OutputPort(Generic[OutputSchema]):
    schema: type[OutputSchema] | ProjectionSchema
    ref: OperationPortRefState


@dataclass(frozen=True)
class ValueOutput(Generic[T]):
    value: Property[T]
    ref: OperationPortRefState


@dataclass(frozen=True)
class Effects:
    reads: bool | tuple[Store, ...]
    writes: bool | tuple[Store, ...]
    external: bool
    transaction: Participation


class OperationDeclaration(author.OperationDeclaration):
    def __init__(self) -> None:
        super().__init__()
        self.effect_spec: Effects | None = None

    def field_ports(self, direction: str, values: tuple[ValuePortState, ...]) -> None:
        if direction == "input":
            self._inputs = values
        else:
            self._outputs = values

    def idempotency(self, reference: OperationPortRefState) -> None:
        self._idempotency = IdempotencyState(reference)

    def to_state(self) -> OperationState:
        state = super().to_state()
        if self.effect_spec is None:
            return state

        def targets(values: bool | tuple[Store, ...]) -> tuple[StoreReferenceState, ...]:
            if values is False or values == ():
                return ()
            resolution = current()
            names = (
                (resolution.target(state.group, None),)
                if values is True
                else tuple(resolution.named(item, state.group) for item in values)
            )
            return tuple(StoreReferenceState(ref=f"#/stores/{name}") for name in sorted(set(names)))

        effects = self.effect_spec
        return replace(
            state,
            effects=OperationEffectsState(
                reads=targets(effects.reads),
                writes=targets(effects.writes),
                external=effects.external,
                transaction=effects.transaction.value,
            ),
        )


class Operation(Generic[P, Q]):
    @overload
    def __init__(
        self: Operation[InputPort[InputSchema], ValueOutput[T]],
        *,
        input: type[InputSchema],
        output: Property[T],
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[Schema], ValueOutput[T]],
        *,
        input: ProjectionSchema,
        output: Property[T],
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[None, ValueOutput[T]], *, input: None = None, output: Property[T]
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[Schema], OutputPort[OutputSchema]],
        *,
        input: ProjectionSchema,
        output: type[OutputSchema],
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[InputSchema], OutputPort[Schema]],
        *,
        input: type[InputSchema],
        output: ProjectionSchema,
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[Schema], OutputPort[Schema]],
        *,
        input: ProjectionSchema,
        output: ProjectionSchema,
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[Schema], None], *, input: ProjectionSchema, output: None = None
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[None, OutputPort[Schema]], *, input: None = None, output: ProjectionSchema
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[InputSchema], OutputPort[OutputSchema]],
        *,
        input: type[InputSchema],
        output: type[OutputSchema],
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[InputSchema], None],
        *,
        input: type[InputSchema],
        output: None = None,
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[None, OutputPort[OutputSchema]],
        *,
        input: None = None,
        output: type[OutputSchema],
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[None, None],
        *,
        input: None = None,
        output: None = None,
    ) -> None: ...

    def __init__(
        self,
        *,
        input: type[Schema] | ProjectionSchema | None = None,
        output: type[Schema] | ProjectionSchema | Property[T] | None = None,
    ) -> None:
        raw = OperationDeclaration()
        for direction, target in (("input", input), ("output", output)):
            if target is None:
                continue
            if isinstance(target, Property):
                if direction != "output":
                    raise author.AuthoringError("Scalar inputs require named Input fields")
                raw.outputs(target.ref)
                continue
            if isinstance(target, type) and issubclass(target, Input):
                if direction != "input" or target.__bases__ != (Input,):
                    raise author.AuthoringError("Field-port direction or inheritance is invalid")
                values: list[ValuePortState] = []
                for name, member in local_fields(target).items():
                    state = member.spec.to_state()
                    if state.ref is None or state != SchemaFieldState(
                        kind=state.kind, ref=state.ref
                    ):
                        raise author.AuthoringError(
                            "Field ports require unmodified value references"
                        )
                    values.append(ValuePortState(state.ref, name))
                if not values:
                    raise author.AuthoringError(
                        "Use an absent port instead of an empty field-port declaration"
                    )
                raw.field_ports(direction, tuple(values))
            elif direction == "input":
                raw.inputs(schema_ref(target))
            else:
                raw.outputs(schema_ref(target))
        self.raw = raw
        # The overloads constrain P/Q to the exact present or absent port combination.
        self.input = cast(P, None if input is None else InputPort(input, raw.input(0)))
        self.output = cast(
            Q,
            None
            if output is None
            else (
                ValueOutput(output, raw.output(0))
                if isinstance(output, Property)
                else OutputPort(output, raw.output(0))
            ),
        )
        self.ref: author.OperationRef | None = None

    @overload
    def query(
        self: Operation[InputPort[InputSchema], OutputPort[OutputSchema]],
        query: TransactionHandle[InputSchema, OutputSchema],
    ) -> Operation[InputPort[InputSchema], OutputPort[OutputSchema]]: ...

    @overload
    def query(self, query: ReadHandle) -> Self: ...

    def query(self, query: ReadHandle | TransactionHandle[InputSchema, OutputSchema]) -> object:
        self.raw.query(query.ref)
        return self

    def requires(self, *policies: Policy[Context]) -> Self:
        self.raw.requires(*(item.ref for item in policies))
        return self

    def failures(self, *failures: Failure) -> Self:
        self.raw.failures(*(item.ref for item in failures))
        return self

    def effects(
        self,
        *,
        reads: bool | tuple[Store, ...] = False,
        writes: bool | tuple[Store, ...] = False,
        external: bool = False,
        transaction: Participation = Participation.FORBIDDEN,
    ) -> Self:
        if external and transaction is Participation.PARTICIPANT:
            raise author.AuthoringError("Transaction participants cannot perform external effects")
        self.raw.effect_spec = Effects(reads, writes, external, transaction)
        return self

    def reference(self) -> author.OperationRef:
        if self.ref is None:
            raise author.AuthoringError("Operation must be registered")
        return self.ref

    def emits(self, *events: Event[T]) -> Self:
        self.raw.emits(*(item.reference() for item in events))
        return self

    def emission(self, event: Event[T], value: EmissionValue[T]) -> Self:
        if any(owner != self.raw.ref() for owner in value.owners):
            raise author.AuthoringError("Emission value belongs to a different operation")
        self.raw.emission(event.reference(), value.raw)
        return self

    def mutation(self, value: Mutation) -> Self:
        if any(owner != self.raw.ref() for owner in value.owners()):
            raise author.AuthoringError("Mutation assignment belongs to a different operation")
        self.raw.mutation(value.raw)
        return self

    def database_failures(self, *values: DatabaseFailure) -> Self:
        self.raw.database_failures(*(item.raw for item in values))
        return self

    def use_failures(self, *values: FailureProfile) -> Self:
        self.raw.use_failures(*(item.raw for item in values))
        return self

    def description(self, value: str) -> Self:
        self.raw.description(value)
        return self

    def role(self, value: OperationRole) -> Self:
        require_choice(value, OperationRole)
        self.raw.role(value.value)
        return self

    def authenticated(self, value: bool = True) -> Self:
        self.raw.authenticated(value)
        return self

    def mode(self, value: Literal["sync", "async"]) -> Self:
        self.raw.mode(value)
        return self

    def async_(self, value: bool = True) -> Self:
        self.raw.async_(value)
        return self

    def timeout(self, seconds: int) -> Self:
        self.raw.timeout(seconds)
        return self

    def rate_limit(self, *, limit: int, window: int) -> Self:
        self.raw.rate_limit(limit=limit, window=window)
        return self

    def cache(self, *, ttl: int) -> Self:
        self.raw.cache(ttl=ttl)
        return self

    def transactional(self, required: bool = True) -> Self:
        self.raw.transactional(required)
        return self

    def retry(self, *, max_attempts: int, backoff: int | None = None) -> Self:
        self.raw.retry(max_attempts=max_attempts, backoff=backoff)
        return self

    def audit(self, required: bool = True) -> Self:
        self.raw.audit(required)
        return self

    def tags(self, *values: str) -> Self:
        self.raw.tags(*values)
        return self

    def explain(self, kind: ExplanationKind, text: str) -> Self:
        self.raw.explain(kind, text)
        return self

    def check(self, rule: Expression[Context], failure: Failure) -> Self:
        self.raw.check(rule.ref, failure.ref)
        return self

    def scope(self, field: Field[T], policy: Policy[ContextType], slot: ScalarSlot[T]) -> Self:
        if slot.owner is not policy.context:
            raise author.AuthoringError("Scope slot belongs to a different policy context")
        self.raw.scope(author.scope_binding(field.reference(), policy.ref, slot.name))
        return self

    def idempotent_by(self, port: InputPort[InputSchema] | InputField[T]) -> Self:
        reference = port.port if isinstance(port, InputField) else port.ref
        if reference.operation != self.raw.ref():
            raise author.AuthoringError("Idempotency input belongs to a different operation")
        self.raw.idempotency(reference)
        return self

    def invalidates(self, *values: Operation[P, Q]) -> Self:
        refs: list[author.Ref] = []
        for item in values:
            if item.ref is None:
                raise author.AuthoringError("Invalidated operations must be registered")
            refs.append(item.ref)
        self.raw.invalidates(*refs)
        return self

    def facets(self, facets: OperationFacets) -> Self:
        if facets.http is not None:
            facets.http.attach(self.raw)
        self.raw.facets(
            http=None if facets.http is None else facets.http.raw,
            websocket=None if facets.websocket is None else facets.websocket.raw,
            rpc=None if facets.rpc is None else facets.rpc.raw,
            schedule=None if facets.schedule is None else facets.schedule.raw,
        )
        return self


operation = Operation
