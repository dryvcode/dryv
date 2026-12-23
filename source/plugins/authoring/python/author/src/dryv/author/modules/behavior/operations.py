"""Operation meaning, typed directional ports, and explicit effect promises."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any, Generic, Literal, Protocol, Self, TypeVar, cast, overload

from dryv.author.contracts import (
    DurationState,
    IdempotencyState,
    OperationEffectsState,
    OperationPortRefState,
    OperationState,
    PolicyProvidedValueState,
    QueryEnvelopeMember,
    SchemaFieldState,
    StoreReferenceState,
    TrustedKeyState,
    ValuePortState,
)
from dryv.author.contracts.foundation.metadata import KindChoice
from dryv.author.contracts.foundation.roles import CostRole
from dryv.author.contracts.foundation.vocabulary import OperationRole, Participation, require_choice
from dryv.author.modules.behavior.behavior import (
    DurationInput,
    ExecutionSetting,
    Inherit,
    UnknownProperties,
    _duration,
    scope_binding,
)
from dryv.author.modules.behavior.behavior import OperationDeclaration as _OperationDeclaration
from dryv.author.modules.behavior.handles import (
    EitherPolicy,
    Expression,
    Failure,
    Policy,
    PolicyValue,
    ReadHandle,
    TransactionHandle,
)
from dryv.author.modules.foundation.contexts import Context, ScalarSlot
from dryv.author.modules.foundation.core import AuthoringError, OperationRef, Ref
from dryv.author.modules.foundation.metadata import explanation_kind
from dryv.author.modules.foundation.property import Property
from dryv.author.modules.foundation.values import PropertyInfo
from dryv.author.modules.persistence.stores import Store, current
from dryv.author.modules.schema.fields import (
    Field,
    FieldInfo,
    Input,
    ProjectionSchema,
    Schema,
    fields_of,
    local_fields,
    schema_ref,
)

if TYPE_CHECKING:
    from dryv.author.modules.behavior.events import EmissionValue, Event
    from dryv.author.modules.composition.registration import SourceGroup
    from dryv.author.modules.interface.facets import Http, OperationFacets, Rpc, Schedule, WebSocket
    from dryv.author.modules.persistence.bindings import ParameterBinding
    from dryv.author.modules.persistence.envelope import ReadEnvelope
    from dryv.author.modules.persistence.mutation import DatabaseFailure, FailureProfile, Mutation

InputSchema = TypeVar("InputSchema", bound=Schema)
OutputSchema = TypeVar("OutputSchema", bound=Schema)
T = TypeVar("T")
ContextType = TypeVar("ContextType", bound=Context)
P = TypeVar("P")
Q = TypeVar("Q")
BoundaryType = TypeVar("BoundaryType")


@dataclass(frozen=True, init=False)
class InputField(Generic[T]):
    port: OperationPortRefState
    field: FieldInfo

    def __init__(self) -> None:
        raise TypeError("Obtain InputField from an Operation declaration")

    @classmethod
    def _of(cls, port: OperationPortRefState, field: FieldInfo) -> Self:
        result = object.__new__(cls)
        object.__setattr__(result, "port", port)
        object.__setattr__(result, "field", field)
        return result

    def at(self, nested: Field[Q]) -> InputField[Q]:
        """The same field of the schema this value holds; through a list, of every item."""
        port = replace(self.port, path=(*(self.port.path or ()), nested.name))
        return InputField[Q]._of(port, nested)


def _input_fields(schema: type[Schema]) -> dict[str, FieldInfo]:
    """An inline input's fields in declaration order, inherited ones first."""
    fields: dict[str, FieldInfo] = {}
    for base in reversed(schema.__mro__):
        if issubclass(base, Input):
            fields.update(local_fields(base))
    return fields


def _schema_list(values: Sequence[object]) -> tuple[type[Schema], ...]:
    """An ordered list of input schemas; each is a schema class and no field name repeats."""
    if not values:
        raise AuthoringError("Use an absent input instead of an empty list of schemas")
    seen: dict[str, type[Schema]] = {}
    schemas: list[type[Schema]] = []
    for item in values:
        if not isinstance(item, type) or not issubclass(item, Schema) or issubclass(item, Input):
            raise AuthoringError("An input list takes schema classes")
        if any(item is previous for previous in schemas):
            raise AuthoringError(f"Input schema {item.__name__} is listed twice")
        for name in fields_of(item):
            if name in seen:
                raise AuthoringError(
                    f"Input field {name!r} appears in both {seen[name].__name__} and {item.__name__}"
                )
            seen[name] = item
        schemas.append(item)
    return tuple(schemas)


@dataclass(frozen=True, init=False)
class InputPort(Generic[InputSchema]):
    schema: type[InputSchema] | ProjectionSchema
    ref: OperationPortRefState

    def __init__(self) -> None:
        raise TypeError("Obtain InputPort from an Operation declaration")

    @classmethod
    def _of(cls, schema: type[InputSchema] | ProjectionSchema, ref: OperationPortRefState) -> Self:
        result = object.__new__(cls)
        object.__setattr__(result, "schema", schema)
        object.__setattr__(result, "ref", ref)
        return result

    def named(self) -> dict[str, InputField[Any]]:
        """Every input field by its name, as a value a read parameter can be bound to."""
        schema = self.schema
        if not isinstance(schema, type):
            return {}
        if issubclass(schema, Input):
            names = tuple(_input_fields(schema))
            return {
                name: InputField[Any]._of(replace(self.ref, index=names.index(name)), member)
                for name, member in _input_fields(schema).items()
            }
        return {
            name: InputField[Any]._of(replace(self.ref, field=name), member)
            for name, member in fields_of(schema).items()
        }

    def field(self, field: Field[T]) -> InputField[T]:
        if field.owner is not self.schema:
            raise AuthoringError("Input field belongs to a different schema")
        if isinstance(self.schema, type) and issubclass(self.schema, Input):
            names = tuple(_input_fields(self.schema))
            return InputField[T]._of(replace(self.ref, index=names.index(field.name)), field)
        return InputField[T]._of(replace(self.ref, field=field.name), field)


@dataclass(frozen=True, init=False)
class OutputPort(Generic[OutputSchema]):
    schema: type[OutputSchema] | ProjectionSchema
    ref: OperationPortRefState

    def __init__(self) -> None:
        raise TypeError("Obtain OutputPort from an Operation declaration")

    @classmethod
    def _of(cls, schema: type[OutputSchema] | ProjectionSchema, ref: OperationPortRefState) -> Self:
        result = object.__new__(cls)
        object.__setattr__(result, "schema", schema)
        object.__setattr__(result, "ref", ref)
        return result


@dataclass(frozen=True, init=False)
class ValueOutput(Generic[T]):
    value: Property[T]
    ref: OperationPortRefState

    def __init__(self) -> None:
        raise TypeError("Obtain ValueOutput from an Operation declaration")

    @classmethod
    def _of(cls, value: Property[T], ref: OperationPortRefState) -> Self:
        result = object.__new__(cls)
        object.__setattr__(result, "value", value)
        object.__setattr__(result, "ref", ref)
        return result


@dataclass(frozen=True, init=False)
class ArrayOutput(Generic[T]):
    value: PropertyInfo | type[Schema] | ProjectionSchema
    ref: OperationPortRefState

    def __init__(self) -> None:
        raise TypeError("Obtain ArrayOutput from an Operation declaration")

    @classmethod
    def _of(
        cls, value: PropertyInfo | type[Schema] | ProjectionSchema, ref: OperationPortRefState
    ) -> Self:
        result = object.__new__(cls)
        object.__setattr__(result, "value", value)
        object.__setattr__(result, "ref", ref)
        return result

    @property
    def schema(self) -> type[Schema] | ProjectionSchema | None:
        return None if isinstance(self.value, PropertyInfo) else self.value


@dataclass(frozen=True)
class Effects:
    reads: bool | tuple[Store, ...]
    writes: bool | tuple[Store, ...]
    external: bool
    transaction: Participation


class OperationDeclaration(_OperationDeclaration):
    def __init__(self) -> None:
        super().__init__()
        self.effect_spec: Effects | None = None

    def field_ports(self, direction: str, values: tuple[ValuePortState, ...]) -> None:
        if direction == "input":
            self._inputs = values
        else:
            self._outputs = values

    def idempotency(self, state: IdempotencyState) -> None:
        self._idempotency = state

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


class _OperationTarget(Protocol):
    @property
    def ref(self) -> OperationRef | None: ...


class Operation(Generic[P, Q]):
    @overload
    def __init__(
        self: Operation[InputPort[InputSchema], ArrayOutput[OutputSchema]],
        *,
        input: type[InputSchema],
        output: type[OutputSchema],
        array: Literal[True],
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[InputSchema], ArrayOutput[Schema]],
        *,
        input: type[InputSchema],
        output: ProjectionSchema,
        array: Literal[True],
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[InputSchema], ArrayOutput[T]],
        *,
        input: type[InputSchema],
        output: Property[T],
        array: Literal[True],
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[Schema], ArrayOutput[OutputSchema]],
        *,
        input: ProjectionSchema,
        output: type[OutputSchema],
        array: Literal[True],
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[Schema], ArrayOutput[Schema]],
        *,
        input: ProjectionSchema,
        output: ProjectionSchema,
        array: Literal[True],
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[Schema], ArrayOutput[T]],
        *,
        input: ProjectionSchema,
        output: Property[T],
        array: Literal[True],
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[None, ArrayOutput[OutputSchema]],
        *,
        input: None = None,
        output: type[OutputSchema],
        array: Literal[True],
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[None, ArrayOutput[Schema]],
        *,
        input: None = None,
        output: ProjectionSchema,
        array: Literal[True],
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[None, ArrayOutput[T]],
        *,
        input: None = None,
        output: Property[T],
        array: Literal[True],
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[InputSchema], ValueOutput[T]],
        *,
        input: type[InputSchema],
        output: Property[T],
        array: Literal[False] = False,
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[Schema], ValueOutput[T]],
        *,
        input: ProjectionSchema,
        output: Property[T],
        array: Literal[False] = False,
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[None, ValueOutput[T]],
        *,
        input: None = None,
        output: Property[T],
        array: Literal[False] = False,
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[Schema], OutputPort[OutputSchema]],
        *,
        input: ProjectionSchema,
        output: type[OutputSchema],
        array: Literal[False] = False,
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[InputSchema], OutputPort[Schema]],
        *,
        input: type[InputSchema],
        output: ProjectionSchema,
        array: Literal[False] = False,
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[Schema], OutputPort[Schema]],
        *,
        input: ProjectionSchema,
        output: ProjectionSchema,
        array: Literal[False] = False,
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[Schema], None],
        *,
        input: ProjectionSchema,
        output: None = None,
        array: Literal[False] = False,
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[None, OutputPort[Schema]],
        *,
        input: None = None,
        output: ProjectionSchema,
        array: Literal[False] = False,
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[InputSchema], OutputPort[OutputSchema]],
        *,
        input: type[InputSchema],
        output: type[OutputSchema],
        array: Literal[False] = False,
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[InputPort[InputSchema], None],
        *,
        input: type[InputSchema],
        output: None = None,
        array: Literal[False] = False,
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[None, OutputPort[OutputSchema]],
        *,
        input: None = None,
        output: type[OutputSchema],
        array: Literal[False] = False,
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[None, None],
        *,
        input: None = None,
        output: None = None,
        array: Literal[False] = False,
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[tuple[InputPort[Schema], ...], OutputPort[OutputSchema]],
        *,
        input: Sequence[type[Schema]],
        output: type[OutputSchema],
        array: Literal[False] = False,
    ) -> None: ...

    @overload
    def __init__(
        self: Operation[tuple[InputPort[Schema], ...], None],
        *,
        input: Sequence[type[Schema]],
        output: None = None,
        array: Literal[False] = False,
    ) -> None: ...

    def __init__(
        self,
        *,
        input: type[Schema] | ProjectionSchema | Sequence[type[Schema]] | None = None,
        output: type[Schema] | ProjectionSchema | Property[T] | None = None,
        array: bool = False,
    ) -> None:
        self.raw = OperationDeclaration()
        self.input = cast(P, None)
        self.output = cast(Q, None)
        self.ref: OperationRef | None = None
        self._group: SourceGroup | None = None
        self._pending_facets: OperationFacets | None = None
        self._set_ports(input=input, output=output, array=array)

    def _set_ports(
        self,
        *,
        input: type[Schema] | ProjectionSchema | Sequence[type[Schema]] | None = None,
        output: type[Schema] | ProjectionSchema | Property[T] | None = None,
        array: bool = False,
    ) -> None:
        raw = self.raw
        listed: tuple[type[Schema], ...] | None = None
        if isinstance(input, Sequence):
            listed = _schema_list(input)
            raw.inputs(*(schema_ref(item) for item in listed))
            input = None
        for direction, target in (("input", input), ("output", output)):
            if target is None:
                continue
            if isinstance(target, Property):
                if direction != "output":
                    raise AuthoringError("Scalar inputs require named Input fields")
                raw.outputs(target.ref)
                continue
            if isinstance(target, type) and issubclass(target, Input):
                if direction != "input" or target is Input or len(target.__bases__) != 1:
                    raise AuthoringError("Field-port direction or inheritance is invalid")
                values: list[ValuePortState] = []
                for name, member in _input_fields(target).items():
                    state = member.spec.to_state()
                    if state.ref is None or state != SchemaFieldState(
                        kind=state.kind,
                        ref=state.ref,
                        optional=state.optional,
                        sensitive=state.sensitive,
                        array=state.array,
                    ):
                        raise AuthoringError(
                            f"Inline input field {name!r} takes a value reference and only optional(), array() "
                            "and sensitive(); declare a schema input for other modifiers"
                        )
                    values.append(
                        ValuePortState(
                            state.ref, name, state.optional, state.sensitive, array=state.array
                        )
                    )
                if not values:
                    raise AuthoringError(
                        "Use an absent port instead of an empty field-port declaration"
                    )
                raw.field_ports(direction, tuple(values))
            elif direction == "input":
                raw.inputs(schema_ref(target))
            else:
                raw.outputs(schema_ref(target))
        if array:
            if output is None:
                raise AuthoringError("An output array requires an output value")
            raw.output_array(output.ref if isinstance(output, Property) else schema_ref(output))
        # The overloads constrain P/Q to the exact present or absent port combination.
        if listed is not None:
            self.input = cast(
                P,
                tuple(
                    InputPort[Schema]._of(item, raw.input(index))
                    for index, item in enumerate(listed)
                ),
            )
        elif input is not None:
            self.input = cast(P, InputPort[Schema]._of(input, raw.input(0)))
        if output is not None:
            self.output = cast(
                Q,
                ArrayOutput[object]._of(output, raw.output(0))
                if array
                else ValueOutput[T]._of(output, raw.output(0))
                if isinstance(output, Property)
                else OutputPort[Schema]._of(output, raw.output(0)),
            )

    @overload
    def query(
        self: Operation[InputPort[InputSchema], OutputPort[OutputSchema]],
        query: TransactionHandle[InputSchema, OutputSchema],
    ) -> Operation[InputPort[InputSchema], OutputPort[OutputSchema]]: ...

    @overload
    def query(
        self: Operation[P, OutputPort[OutputSchema]],
        query: ReadHandle,
        *bindings: ParameterBinding,
        envelope: ReadEnvelope,
        missing: Failure | None = None,
    ) -> Operation[P, OutputPort[OutputSchema]]: ...

    @overload
    def query(
        self,
        query: ReadHandle,
        *bindings: ParameterBinding,
        missing: Failure | None = None,
        envelope: None = None,
    ) -> Self: ...

    def query(
        self,
        query: ReadHandle | TransactionHandle[InputSchema, OutputSchema],
        *bindings: ParameterBinding,
        missing: Failure | None = None,
        envelope: ReadEnvelope | None = None,
    ) -> object:
        from dryv.author.modules.persistence.bindings import bind_parameter, query_parameters
        from dryv.author.modules.persistence.envelope import ReadEnvelope

        if isinstance(query, ReadHandle):
            if query._declaration is not None and query._declaration.owner_parameter is not None:
                parameter, provider = query._declaration.owner_parameter
                bindings = (bind_parameter(parameter, provider), *bindings)
                self.raw.owned_provider = provider.policy.ref.ref()
            mapped: dict[str, QueryEnvelopeMember] | None = None
            if envelope is not None:
                output = self.output
                if not isinstance(envelope, ReadEnvelope) or not isinstance(output, OutputPort):
                    raise AuthoringError("Read envelopes require a schema output port")
                mapped = envelope._state(output.schema)
            self.raw.query(
                query.ref,
                parameters=query_parameters(query, bindings, self.raw.ref()),
                missing=None if missing is None else missing.ref,
                envelope=mapped,
            )
        else:
            if bindings or missing is not None or envelope is not None:
                raise AuthoringError("Transaction queries do not take read parameter bindings")
            self.raw.query(query.ref)
        return self

    def requires(self, *policies: Policy[Context] | EitherPolicy) -> Self:
        self.raw.requires(
            *(
                tuple(member.ref for member in item.policies)
                if isinstance(item, EitherPolicy)
                else item.ref
                for item in policies
            )
        )
        return self

    def failure_field(self, failure: Failure, field: InputField[T]) -> Self:
        """The input a declared failure belongs to."""
        self.raw.failure_field(failure.ref, field.port)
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
            raise AuthoringError("Transaction participants cannot perform external effects")
        self.raw.effect_spec = Effects(reads, writes, external, transaction)
        return self

    def reference(self) -> OperationRef:
        if self.ref is None:
            raise AuthoringError("Operation must be registered")
        return self.ref

    def emits(self, *events: Event[T]) -> Self:
        self.raw.emits(*(item.reference() for item in events))
        return self

    def on(self, *events: Event[T]) -> Self:
        """React to these events; the events and whatever raises them stay unchanged."""
        for item in events:
            item.raw.listen(self.reference())
        return self

    def emission(self, event: Event[T], value: EmissionValue[T]) -> Self:
        if any(owner != self.raw.ref() for owner in value.owners):
            raise AuthoringError("Emission value belongs to a different operation")
        self.raw.emission(event.reference(), value.raw)
        return self

    def mutation(self, value: Mutation) -> Self:
        if any(owner != self.raw.ref() for owner in value.owners()):
            raise AuthoringError("Mutation assignment belongs to a different operation")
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

    def owns(self, field: InputField[Any]) -> Self:
        """The input field that owns what this operation creates, for a flow before sign-in."""
        if field.port.operation != self.raw.ref():
            raise AuthoringError("owns names an input field of this operation")
        if field.port.field is None:
            raise AuthoringError("owns names one input field")
        self.raw.owns(field.port.field)
        return self

    def authenticated(self, value: bool = True) -> Self:
        self.raw.authenticated(value)
        return self

    def background(self) -> Self:
        """Return a durable job handle to the submitter. The output is its eventual result."""
        self.raw.background()
        return self

    def mode(self, value: Literal["sync", "async"]) -> Self:
        self.raw.mode(value)
        return self

    def async_(self, value: bool = True) -> Self:
        self.raw.async_(value)
        return self

    def use(self, *settings: ExecutionSetting) -> Self:
        """Apply reusable settings (Retry, Timeout, Cache, Limit, Once) in order; a later local
        setting of the same kind replaces them. The shared values are never consumed."""
        self.raw.use(*settings)
        return self

    def timeout(self, seconds: DurationInput | ExecutionSetting) -> Self:
        if isinstance(seconds, (DurationState, int)):
            self.raw.timeout(seconds)
            return self
        if not isinstance(seconds, (float, str)) and hasattr(seconds, "apply"):
            self.raw.use(seconds)
            return self
        self.raw.timeout(cast("DurationInput", seconds))
        return self

    def limit(
        self,
        setting: ExecutionSetting | None = None,
        *,
        requests: int | None = None,
        within: DurationInput | None = None,
        key: InputField[T] | TrustedKeyState | None = None,
    ) -> Self:
        """A shared `Limit(...)` value, or `.limit(requests=5, within=60, key=...)`."""
        if setting is not None:
            if requests is not None or within is not None or key is not None:
                raise AuthoringError("limit takes a Limit value or its arguments, not both")
            self.raw.use(setting)
            return self
        if requests is None or within is None or key is None:
            raise AuthoringError("limit needs requests, within and key")
        return self.rate_limit(limit=requests, window=cast("int", within), key=key)

    def once(
        self,
        setting: ExecutionSetting | None = None,
        *,
        key: InputField[Any] | Literal["client"] | None = None,
        boundary: PolicyValue[Any] | Literal["caller"] | None = None,
        retention: DurationInput | None = None,
    ) -> Self:
        """A shared `Once(...)` value, or `.once(key=..., boundary=..., retention=...)`."""
        if setting is not None:
            if key is not None or boundary is not None or retention is not None:
                raise AuthoringError("once takes a Once value or its arguments, not both")
            self.raw.use(setting)
            return self
        if key is None or boundary is None or retention is None:
            raise AuthoringError("once needs key, boundary and retention")
        return self.idempotent_by(key, boundary=boundary, retention=retention)

    def rate_limit(self, *, limit: int, window: int, key: InputField[T] | TrustedKeyState) -> Self:
        """Add a limit keyed by an input of this operation or a trusted value."""
        if isinstance(key, InputField):
            if key.port.operation != self.raw.ref():
                raise AuthoringError("Rate limit input belongs to a different operation")
            self.raw.rate_limit(limit=limit, window=window, key=key.port)
        else:
            self.raw.rate_limit(limit=limit, window=window, key=key)
        return self

    def cache(
        self,
        setting: ExecutionSetting | None = None,
        *,
        ttl: int | None = None,
        shared: bool = False,
    ) -> Self:
        """Reuse results within the verified caller and record scope unless explicitly public.

        Takes a shared `Cache(...)` value, or `ttl=` and `shared=`.
        """
        if setting is not None:
            if ttl is not None or shared:
                raise AuthoringError("cache takes a Cache value or its arguments, not both")
            self.raw.use(setting)
            return self
        if ttl is None:
            raise AuthoringError("cache needs a duration (ttl=) or a Cache value")
        self.raw.cache(ttl=ttl, shared=shared)
        return self

    def transactional(self, required: bool = True) -> Self:
        self.raw.transactional(required)
        return self

    def retry(
        self,
        setting: ExecutionSetting | None = None,
        *,
        max_attempts: int | None = None,
        backoff: DurationInput | None = None,
        growth: Literal["fixed", "exponential"] | None = None,
        ceiling: DurationInput | None = None,
        deadline: Literal["attempt", "call"] | None = None,
    ) -> Self:
        """A shared `Retry(...)` value, or `max_attempts=` with optional `backoff=`, `growth=`,
        `ceiling=` and `deadline=`."""
        if setting is not None:
            if any(v is not None for v in (max_attempts, backoff, growth, ceiling, deadline)):
                raise AuthoringError("retry takes a Retry value or its arguments, not both")
            self.raw.use(setting)
            return self
        if max_attempts is None:
            raise AuthoringError("retry needs max_attempts or a Retry value")
        self.raw.retry(
            max_attempts=max_attempts,
            backoff=backoff,
            growth=growth,
            ceiling=ceiling,
            deadline=deadline,
        )
        return self

    def audit(self, required: bool = True) -> Self:
        self.raw.audit(required)
        return self

    def tags(self, *values: str) -> Self:
        self.raw.tags(*values)
        return self

    def roles(self, *values: str) -> Self:
        self.raw.roles(*values)
        return self

    def cost(self, value: CostRole | Literal["cheap", "costly"]) -> Self:
        """A planning hint about the work one call does; never relaxes bounds or access."""
        self.raw.cost(value)
        return self

    def expiry(self, value: DurationInput) -> Self:
        """How long an approval decision stays valid; needs `confirm`."""
        self.raw.expiry(value)
        return self

    def stream_limits(
        self,
        *,
        message_bytes: int | None = None,
        messages: int | None = None,
        idle: DurationInput | None = None,
        buffer: int | None = None,
        pressure: Literal["wait", "fail"] | None = None,
        half_close: Literal["allowed", "refused"] | None = None,
        partial: Literal["failure", "end"] | None = None,
        resume: Literal["reopen"] | tuple[Literal["cursor"], str] | None = None,
    ) -> Self:
        """Bound and end a stream; the operation must stream an input or its output."""
        self.raw.stream_limits(
            message_bytes=message_bytes,
            messages=messages,
            idle=idle,
            buffer=buffer,
            pressure=pressure,
            half_close=half_close,
            partial=partial,
            resume=resume,
        )
        return self

    def notes(self, kind: KindChoice, text: str) -> Self:
        self.raw.notes(explanation_kind(kind), text)
        return self

    def check(self, rule: Expression[Context], failure: Failure) -> Self:
        self.raw.check(rule.ref, failure.ref)
        return self

    @overload
    def scope(self, field: Field[T], policy: PolicyValue[T]) -> Self: ...

    @overload
    def scope(self, field: Field[T], policy: Policy[ContextType], slot: ScalarSlot[T]) -> Self: ...

    def scope(
        self,
        field: Field[T],
        policy: Policy[ContextType] | PolicyValue[T],
        slot: ScalarSlot[T] | None = None,
    ) -> Self:
        if isinstance(policy, PolicyValue):
            if slot is not None:
                raise AuthoringError("A policy field already specifies its scope slot")
            self.raw.scope(scope_binding(field.reference(), policy.policy.ref, policy.slot.name))
            return self
        if slot is None or slot.owner is not policy.context:
            raise AuthoringError("Scope slot belongs to a different policy context")
        self.raw.scope(scope_binding(field.reference(), policy.ref, slot.name))
        return self

    def across(self, *schemas: type[Schema]) -> Self:
        """Work on these owned schemas across owners; needs an authorization policy."""
        self.raw.across(*(schema_ref(schema) for schema in schemas))
        return self

    def confirm(self, *inputs: InputField[Any]) -> Self:
        """Require a one-time approval of these inputs for the current caller and target."""
        self.raw.confirm(*(item.port for item in inputs))
        return self

    def idempotent_by(
        self,
        port: InputField[T] | Literal["client"],
        *,
        boundary: PolicyValue[BoundaryType] | Literal["caller"],
        retention: DurationInput,
    ) -> Self:
        """Remember the result by operation, trusted identity and key for the given duration."""
        if isinstance(port, InputField) and port.port.operation != self.raw.ref():
            raise AuthoringError("Idempotency input belongs to a different operation")
        self.raw.idempotency(
            IdempotencyState(
                port.port if isinstance(port, InputField) else port,
                PolicyProvidedValueState(policy=boundary.policy.ref.ref(), name=boundary.slot.name)
                if isinstance(boundary, PolicyValue)
                else boundary,
                _duration(retention, "replay retention"),
            )
        )
        return self

    def unknown_properties(self, policy: UnknownProperties) -> Self:
        """What to do with input properties the contract does not declare."""
        self.raw.unknown_properties(policy)
        return self

    def streams(
        self, *ports: InputField[Any] | OutputPort[Any] | ValueOutput[Any] | ArrayOutput[Any]
    ) -> Self:
        """The named inputs, or the output, are sequences that arrive over time."""
        self.raw.streams(*(x.port if isinstance(x, InputField) else x.ref for x in ports))
        return self

    def invalidates(self, *values: _OperationTarget) -> Self:
        refs: list[Ref] = []
        for item in values:
            if not isinstance(item, Operation):
                raise AuthoringError("Invalidation targets must be operations")
            if item.ref is None:
                raise AuthoringError("Invalidated operations must be registered")
            refs.append(item.ref)
        self.raw.invalidates(*refs)
        return self

    @property
    def group(self) -> SourceGroup | None:
        """The group this operation was registered in; unset until registration."""
        return self._group

    @group.setter
    def group(self, value: SourceGroup | None) -> None:
        self._group = value
        pending, self._pending_facets = self._pending_facets, None
        if value is not None and pending is not None:
            # Facets written inline on a class are built once the group's HTTP scope is known,
            # so inherited placement and confirmation match the post-registration form.
            self._build_facets(pending)

    def facets(self, *values: Any) -> Self:
        """Reachability: one container, or one typed facet per kind."""
        from dryv.author.modules.interface.facets import OperationFacets as _Facets

        if len(values) == 1 and isinstance(values[0], (tuple, list)):
            values = tuple(values[0])
        if len(values) == 1 and isinstance(values[0], _Facets):
            facets = values[0]
        else:
            facets = _Facets.of(*values)
        if facets.http is not None:
            facets.http._validate_attachment(self.raw)
        rpc = None if isinstance(facets.rpc, Inherit) else facets.rpc
        for value in (facets.websocket, rpc, facets.schedule):
            if value is not None:
                value._validate_attachment(self.raw)
        self.raw.rpc_excluded = facets.rpc is None
        # Ownership is claimed now, so a facet already used by another operation is refused here
        # whether or not the group's scope is known yet.
        self._claim_facets(facets)
        if self._group is None and self.ref is None:
            self._pending_facets = facets
            return self
        self._build_facets(facets)
        return self

    def _claim_facets(self, facets: OperationFacets) -> None:
        rpc = None if isinstance(facets.rpc, Inherit) else facets.rpc
        if facets.http is not None:
            facets.http.attach(self.raw)
        for value in (facets.websocket, rpc, facets.schedule):
            if value is not None:
                value._attach(self.raw)

    def _build_facets(self, facets: OperationFacets) -> None:
        rpc = None if isinstance(facets.rpc, Inherit) else facets.rpc
        if facets.http is not None:
            http = facets.http
            # An explicit scope can be checked immediately. App settings arrive at capture.
            if http._scope is not None:
                http.resolved(self.input, self.output, http._scope)
            self.raw.http_route_scope = http._scope
            self.raw.http_render = lambda scope: http.resolved(self.input, self.output, scope)
        self.raw.facets(
            http=None if facets.http is None else facets.http.raw,
            websocket=None if facets.websocket is None else facets.websocket.raw,
            rpc=None if rpc is None else rpc.raw,
            schedule=None if facets.schedule is None else facets.schedule.raw,
        )


class NamedOperation:
    """Fluent declaration of one registered operation. Its typed ports live on the value."""

    def __init__(self, value: Operation[Any, Any]) -> None:
        self.value = value
        self.raw = value.raw
        self._written: set[str] = set()

    @property
    def ref(self) -> OperationRef | None:
        return self.value.ref

    def reference(self) -> OperationRef:
        return self.value.reference()

    def _claim(self, name: str) -> None:
        if name in self._written:
            raise AuthoringError(f"Operation {name} is already set")
        self._written.add(name)

    def input(self, *schemas: type[Schema] | ProjectionSchema) -> Self:
        from dryv.author.modules.schema.spread import spread

        self._claim("input")
        if len(schemas) == 1:
            self.value._set_ports(input=schemas[0])
        elif all(isinstance(schema, type) for schema in schemas):
            self.value._set_ports(input=spread(*cast("tuple[type[Schema], ...]", schemas)))
        else:
            raise AuthoringError("A combined input takes schema classes")
        return self

    def output(self, schema: type[Schema] | ProjectionSchema | Property[Any]) -> Self:
        self._claim("output")
        self.value._set_ports(output=schema)
        return self

    def requires(self, *policies: Policy[Context] | EitherPolicy) -> Self:
        self._claim("requires")
        self.value.requires(*policies)
        return self

    def fails(self, *failures: Failure) -> Self:
        self._claim("failures")
        self.value.failures(*failures)
        return self

    def emits(self, *events: Event[Any]) -> Self:
        self._claim("emits")
        self.value.emits(*events)
        return self

    def tags(self, *values: str) -> Self:
        self.value.tags(*values)
        return self

    def facets(self, *values: Http | Rpc | WebSocket | Schedule | OperationFacets) -> Self:
        self._claim("facets")
        self.value.facets(*values)
        return self


operation = Operation
