"""Typed transaction values and bindings; no records execute during authoring."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, Protocol, Self, TypeVar, cast, overload

from dryv.author.modules.behavior.handles import (
    PolicyValue,
)
from dryv.author.modules.behavior.operations import (
    InputField,
)
from dryv.author.modules.foundation.contexts import ObjectSlot, ScalarSlot, Slot
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.foundation.property import Property
from dryv.author.modules.persistence.bindings import ParameterBinding, bind_parameter
from dryv.author.modules.persistence.change import Change, HookBinding
from dryv.author.modules.persistence.change import binding as change_binding
from dryv.author.modules.persistence.query import Parameter
from dryv.author.modules.persistence.transactions import (
    TransactionReference,
)
from dryv.author.modules.schema.collections import ArrayElement, array_element, require_element
from dryv.author.modules.schema.fields import (
    Field,
    FieldInfo,
    ProjectionSchema,
    Schema,
    field_shape,
    fields_of,
)

InputSchema = TypeVar("InputSchema", bound=Schema)
OutputSchema = TypeVar("OutputSchema", bound=Schema)
T = TypeVar("T")
ValueType = TypeVar("ValueType", covariant=True)
FieldSchema = TypeVar("FieldSchema", bound=Schema)
C = TypeVar("C", bound=Schema)


@dataclass
class Scope:
    active: bool = True
    parent: Scope | None = None

    def accepts(self, source: Scope) -> bool:
        if not self.active or not source.active:
            return False
        scope: Scope | None = self
        while scope is not None:
            if scope is source:
                return True
            scope = scope.parent
        return False


class SymbolicInfo(Protocol):
    @property
    def raw(self) -> TransactionReference: ...

    @property
    def scope(self) -> Scope: ...


@dataclass(frozen=True, init=False, kw_only=True)
class Value(Generic[ValueType]):
    raw: TransactionReference
    scope: Scope
    _element: ArrayElement | None = None

    def __init__(self) -> None:
        raise TypeError(
            "Obtain transaction values and bindings through Transaction, bind or result"
        )

    @classmethod
    def _of(
        cls, raw: TransactionReference, scope: Scope, *, element: ArrayElement | None = None
    ) -> Self:
        instance = object.__new__(cls)
        object.__setattr__(instance, "raw", raw)
        object.__setattr__(instance, "scope", scope)
        object.__setattr__(instance, "_element", element)
        return instance

    def __bool__(self) -> bool:
        raise TypeError("Symbolic values cannot drive Python control flow")

    @overload
    def item(self: Value[list[C]], index: int) -> ObjectValue[C]: ...

    @overload
    def item(self: Value[list[T]], index: int) -> Value[T]: ...

    def item(self: Value[list[T]] | Value[list[C]], index: int) -> Value[T] | ObjectValue[C]:
        if not self.scope.active:
            raise AuthoringError("Transaction value escaped its scope")
        element = require_element(self._element, index)
        raw = self.raw.at(str(index))
        if element.shape is not None:
            return ObjectValue[C]._object(
                cast(type[C] | ProjectionSchema, element.shape), raw, self.scope
            )
        return Value[T]._of(raw, self.scope)


@dataclass(frozen=True, init=False)
class ObjectValue(Value[InputSchema]):
    schema: type[InputSchema] | ProjectionSchema
    _present: bool = True

    def __init__(self) -> None:
        raise TypeError(
            "Obtain transaction values and bindings through Transaction, bind or result"
        )

    @classmethod
    def _object(
        cls,
        schema: type[InputSchema] | ProjectionSchema,
        raw: TransactionReference,
        scope: Scope,
        *,
        present: bool = True,
    ) -> Self:
        instance = object.__new__(cls)
        object.__setattr__(instance, "schema", schema)
        object.__setattr__(instance, "raw", raw)
        object.__setattr__(instance, "scope", scope)
        object.__setattr__(instance, "_present", present)
        return instance

    def __bool__(self) -> bool:
        raise TypeError("Symbolic values cannot drive Python control flow")

    @overload
    def field(self, field: Field[FieldSchema]) -> ObjectValue[FieldSchema]: ...

    @overload
    def field(self, field: Field[T]) -> Value[T]: ...

    def field(self, field: Field[T] | Field[FieldSchema]) -> Value[T] | ObjectValue[FieldSchema]:
        if not self.scope.active:
            raise AuthoringError("Transaction value escaped its scope")
        if not self._present:
            raise AuthoringError("Nested paths require a present named object")
        if isinstance(self.schema, ProjectionSchema):
            raise AuthoringError(
                "Builder projection values support whole-value forwarding, not inferred fields"
            )
        if field.owner not in self.schema.__mro__:
            raise AuthoringError("Symbolic field belongs to a different schema or composite")
        raw = self.raw.at(field.name)
        shape = field_shape(field, optional=True)
        if shape is not None:
            return ObjectValue[FieldSchema]._object(
                cast(type[FieldSchema] | ProjectionSchema, shape),
                raw,
                self.scope,
                present=not field.spec.to_state().optional,
            )
        return Value[T]._of(raw, self.scope, element=array_element(field))


@dataclass(frozen=True, init=False)
class Construction(Value[C]):
    """An object binding, not a navigable runtime record or schema declaration."""

    schema: type[C]

    def __init__(self) -> None:
        raise TypeError("Construct object bindings through Transaction.object")

    @classmethod
    def _assembled(cls, schema: type[C], raw: TransactionReference, scope: Scope) -> Self:
        value = object.__new__(cls)
        object.__setattr__(value, "schema", schema)
        object.__setattr__(value, "raw", raw)
        object.__setattr__(value, "scope", scope)
        return value


@overload
def property_value(
    property: Property[C], raw: TransactionReference, scope: Scope
) -> ObjectValue[C]: ...


@overload
def property_value(property: Property[T], raw: TransactionReference, scope: Scope) -> Value[T]: ...


def property_value(
    property: Property[T] | Property[C], raw: TransactionReference, scope: Scope
) -> Value[T] | ObjectValue[C]:
    if property._shape is None:
        return Value[T]._of(raw, scope)
    return ObjectValue[C]._object(cast(type[C], property._shape), raw, scope)


@dataclass(frozen=True, init=False)
class FieldBinding:
    field: FieldInfo
    value: SymbolicInfo

    def __init__(self) -> None:
        raise TypeError(
            "Obtain transaction values and bindings through Transaction, bind or result"
        )

    @classmethod
    def _of(cls, field: FieldInfo, value: SymbolicInfo) -> Self:
        instance = object.__new__(cls)
        object.__setattr__(instance, "field", field)
        object.__setattr__(instance, "value", value)
        return instance


@dataclass(frozen=True, init=False)
class ContextBinding:
    slot: Slot
    value: SymbolicInfo

    def __init__(self) -> None:
        raise TypeError(
            "Obtain transaction values and bindings through Transaction, bind or result"
        )

    @classmethod
    def _of(cls, slot: Slot, value: SymbolicInfo) -> Self:
        instance = object.__new__(cls)
        object.__setattr__(instance, "slot", slot)
        object.__setattr__(instance, "value", value)
        return instance


@overload
def bind(field: Parameter[T], value: InputField[T] | PolicyValue[T]) -> ParameterBinding: ...


@overload
def bind(field: InputField[T], value: Change[T]) -> HookBinding: ...


@overload
def bind(field: Field[T], value: Value[T]) -> FieldBinding: ...


@overload
def bind(field: ScalarSlot[T], value: Value[T]) -> ContextBinding: ...


@overload
def bind(field: ObjectSlot[C], value: Value[C]) -> ContextBinding: ...


def bind(
    field: Field[T] | ScalarSlot[T] | ObjectSlot[C] | InputField[T] | Parameter[T],
    value: Value[T] | Value[C] | Change[T] | InputField[T] | PolicyValue[T],
) -> FieldBinding | ContextBinding | HookBinding | ParameterBinding:
    if isinstance(field, Parameter):
        if not isinstance(value, (InputField, PolicyValue)):
            raise AuthoringError("Read parameters require operation inputs or policy values")
        return bind_parameter(field, value)
    if isinstance(value, (InputField, PolicyValue)):
        raise AuthoringError("Read parameter sources require a parameter target")
    if isinstance(field, InputField):
        if not isinstance(value, Change):
            raise AuthoringError("Storage hook ports require change values")
        return change_binding(field, value)
    if isinstance(value, Change):
        raise AuthoringError("Change values require operation input-field targets")
    return (
        ContextBinding._of(field, value)
        if isinstance(field, Slot)
        else FieldBinding._of(field, value)
    )


@dataclass(frozen=True, init=False)
class Result(Generic[OutputSchema]):
    schema: type[OutputSchema] | ProjectionSchema
    values: tuple[FieldBinding, ...] | ObjectValue[OutputSchema] | Construction[OutputSchema]

    def __init__(self) -> None:
        raise TypeError(
            "Obtain transaction values and bindings through Transaction, bind or result"
        )

    @classmethod
    def _of(
        cls,
        schema: type[OutputSchema] | ProjectionSchema,
        values: tuple[FieldBinding, ...] | ObjectValue[OutputSchema] | Construction[OutputSchema],
    ) -> Self:
        instance = object.__new__(cls)
        object.__setattr__(instance, "schema", schema)
        object.__setattr__(instance, "values", values)
        return instance


@overload
def result(schema: type[OutputSchema], *values: FieldBinding) -> Result[OutputSchema]: ...


@overload
def result(
    schema: type[OutputSchema], value: ObjectValue[OutputSchema] | Construction[OutputSchema], /
) -> Result[OutputSchema]: ...


@overload
def result(
    schema: ProjectionSchema, value: ObjectValue[Schema] | Construction[Schema], /
) -> Result[Schema]: ...


def result(
    schema: type[OutputSchema] | ProjectionSchema,
    *values: FieldBinding | ObjectValue[OutputSchema] | Construction[OutputSchema],
) -> Result[OutputSchema]:
    if len(values) == 1 and isinstance(values[0], Value):
        return Result[OutputSchema]._of(schema, values[0])
    if any(isinstance(value, Value) for value in values):
        raise AuthoringError("Use one whole value or field bindings, not both")
    return Result[OutputSchema]._of(
        schema, tuple(value for value in values if isinstance(value, FieldBinding))
    )


def bound_values(
    schema: type[Schema] | ProjectionSchema,
    values: tuple[FieldBinding | Value[C], ...] | Value[C],
    scope: Scope,
) -> dict[str, TransactionReference] | TransactionReference:
    if isinstance(values, Value):
        if not isinstance(values, (ObjectValue, Construction)):
            raise AuthoringError("Whole bindings require a named or constructed object value")
        if not scope.accepts(values.scope):
            raise AuthoringError("Transaction value escaped its scope")
        if values.schema is not schema:
            raise AuthoringError("Whole transaction value belongs to a different schema")
        return values.raw
    if len(values) == 1 and isinstance(values[0], Value):
        return bound_values(schema, values[0], scope)
    if any(isinstance(value, Value) for value in values):
        raise AuthoringError("Use one whole value or field bindings, not both")
    if isinstance(schema, ProjectionSchema):
        raise AuthoringError("Builder projection bindings require a whole value")
    found: dict[str, TransactionReference] = {}
    for binding in values:
        if not isinstance(binding, FieldBinding):
            raise AuthoringError("Expected field bindings")
        if not scope.accepts(binding.value.scope):
            raise AuthoringError("Transaction value escaped its scope")
        if binding.field.owner is not schema:
            raise AuthoringError("Binding field belongs to a different schema")
        if binding.field.name in found:
            raise AuthoringError(f"Duplicate binding: {binding.field.name}")
        found[binding.field.name] = binding.value.raw
    required = {
        name for name, field in fields_of(schema).items() if not field.spec.to_state().optional
    }
    if not required <= found.keys():
        raise AuthoringError(f"Missing bindings: {', '.join(sorted(required - found.keys()))}")
    return found
