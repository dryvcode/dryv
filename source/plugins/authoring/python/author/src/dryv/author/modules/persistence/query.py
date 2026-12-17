"""Typed query symbols. Names identify parameters; they never infer value contracts."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Generic, Literal, Protocol, Self, TypeAlias, TypeVar, get_args, overload

from dryv.author.contracts import (
    QueryAllOfState,
    QueryAnyOfState,
    QueryNotState,
    QueryOperator,
    QueryOrderState,
    QueryPredicateState,
)
from dryv.author.modules.foundation.core import AuthoringError, Ref
from dryv.author.modules.foundation.property import Property
from dryv.author.modules.foundation.values import canonical_literal
from dryv.author.modules.persistence.queries import QueryArgument, QueryColumn, QueryRow
from dryv.author.modules.schema.fields import Field, FieldInfo, Schema, schema_ref

T = TypeVar("T")
Operand = TypeVar("Operand")
ComparisonOperator: TypeAlias = Literal[
    "equal",
    "not-equal",
    "less-than",
    "less-than-or-equal",
    "greater-than",
    "greater-than-or-equal",
]
TextOperator: TypeAlias = Literal["contains", "starts-with", "ends-with"]


class Parameters:
    def __init_subclass__(cls) -> None:
        if cls.__bases__ != (Parameters,):
            raise AuthoringError("Parameters require a direct Parameters subclass")

    def __new__(cls) -> Self:
        raise TypeError("Query parameters are declarations, not records")


class ParameterInfo:
    name: str
    owner: type[Parameters] | None
    optional: bool
    absent: Literal["skip", "empty", "require"] | None
    array: bool

    def reference(self) -> Ref:
        raise NotImplementedError


class Parameter(ParameterInfo, Generic[T]):
    def __init__(
        self,
        value: Property[T] | type[Property[T]],
        *,
        optional: bool = False,
        absent: Literal["skip", "empty", "require"] | None = None,
        array: bool = False,
    ) -> None:
        self.array = array
        if isinstance(value, type) and issubclass(value, Property):
            from dryv.author.modules.foundation.families import family_reference

            family_base = family_reference(value)
            value = Property[T](family_base.ref, family_base._shape)
        if absent is not None:
            if absent not in ("skip", "empty", "require"):
                raise AuthoringError("absent is skip, empty or require")
            if not optional:
                raise AuthoringError("absent applies to an optional parameter")
        self.value, self.optional, self.absent = value, optional, absent
        self.owner: type[Parameters] | None = None
        self.name = ""

    def __set_name__(self, owner: type[Parameters], name: str) -> None:
        if self.owner is not None:
            raise AuthoringError("Query parameter cannot be reused")
        self.owner, self.name = owner, name

    def reference(self) -> Ref:
        return self.value.ref


def parameters(value: type[Parameters]) -> dict[str, ParameterInfo]:
    if value.__bases__ != (Parameters,):
        raise AuthoringError("Parameters require a direct Parameters subclass")
    return {name: item for name, item in vars(value).items() if isinstance(item, ParameterInfo)}


class QueryScope:
    def __init__(self, parameters: type[Parameters] | None) -> None:
        self.parameters = parameters
        self.active = True

    def check(self) -> None:
        if not self.active:
            raise AuthoringError("Query symbol escaped its callback scope")


@dataclass(frozen=True, init=False)
class Argument(Generic[T]):
    parameter: Parameter[T]
    scope: QueryScope

    def __init__(self) -> None:
        raise TypeError("Obtain query arguments from their callback parameter handles")

    @classmethod
    def _of(cls, parameter: Parameter[T], scope: QueryScope) -> Self:
        result = object.__new__(cls)
        object.__setattr__(result, "parameter", parameter)
        object.__setattr__(result, "scope", scope)
        return result


class ArgumentInfo(Protocol):
    @property
    def parameter(self) -> ParameterInfo: ...

    @property
    def scope(self) -> QueryScope: ...


class Arguments:
    def __init__(self, scope: QueryScope) -> None:
        self.scope = scope

    def field(self, value: Parameter[T]) -> Argument[T]:
        self.scope.check()
        if value.owner is not self.scope.parameters or value.owner is None:
            raise AuthoringError("Query parameter belongs to a different declaration")
        return Argument._of(value, self.scope)


@dataclass(frozen=True, init=False)
class Predicate:
    state: QueryPredicateState
    scope: QueryScope

    def __init__(self) -> None:
        raise TypeError("Obtain query predicates through typed callback values")

    @classmethod
    def _of(cls, state: QueryPredicateState, scope: QueryScope) -> Self:
        result = object.__new__(cls)
        object.__setattr__(result, "state", state)
        object.__setattr__(result, "scope", scope)
        return result

    def __bool__(self) -> bool:
        raise TypeError("Query predicates cannot drive Python control flow")


@dataclass(frozen=True, init=False)
class Order:
    state: QueryOrderState
    scope: QueryScope

    def __init__(self) -> None:
        raise TypeError("Obtain query ordering through typed callback values")

    @classmethod
    def _of(cls, state: QueryOrderState, scope: QueryScope) -> Self:
        result = object.__new__(cls)
        object.__setattr__(result, "state", state)
        object.__setattr__(result, "scope", scope)
        return result


@dataclass(frozen=True, init=False)
class QueryValue(Generic[T]):
    column: QueryColumn
    scope: QueryScope

    def __init__(self) -> None:
        raise TypeError("Obtain query values through typed callback fields")

    @classmethod
    def _of(cls, column: QueryColumn, scope: QueryScope) -> Self:
        result = object.__new__(cls)
        object.__setattr__(result, "column", column)
        object.__setattr__(result, "scope", scope)
        return result

    @overload
    def compare(
        self: QueryValue[str] | QueryValue[str | None],
        operator: TextOperator,
        argument: Argument[str],
    ) -> Predicate: ...

    @overload
    def compare(
        self: QueryValue[Operand | None], operator: ComparisonOperator, argument: Argument[Operand]
    ) -> Predicate: ...

    @overload
    def compare(self, operator: ComparisonOperator, argument: Argument[T]) -> Predicate: ...

    def compare(self, operator: QueryOperator, argument: ArgumentInfo) -> Predicate:
        return self._compare(operator, argument)

    def _compare(self, operator: QueryOperator, argument: ArgumentInfo) -> Predicate:
        self.scope.check()
        if operator not in get_args(QueryOperator):
            raise AuthoringError("Unsupported canonical query operator")
        if argument.scope is not self.scope:
            raise AuthoringError("Query argument belongs to another scope")
        if (operator in ("in", "not-in")) != argument.parameter.array:
            raise AuthoringError(
                f"{operator} takes a list parameter, Parameter(..., array=True); "
                "every other condition takes a single value"
            )
        return Predicate._of(
            self.column.compare(operator, QueryArgument(argument.parameter.name)), self.scope
        )

    @overload
    def equal(self: QueryValue[Operand | None], argument: Argument[Operand]) -> Predicate: ...

    @overload
    def equal(self, argument: Argument[T]) -> Predicate: ...

    def equal(self, argument: ArgumentInfo) -> Predicate:
        return self._compare("equal", argument)

    def is_in(self, argument: Argument[T]) -> Predicate:
        """The value is one of a list parameter: `Parameter(Text, array=True)`."""
        return self._compare("in", argument)

    def not_in(self, argument: Argument[T]) -> Predicate:
        """The value is none of a list parameter."""
        return self._compare("not-in", argument)

    @overload
    def not_equal(self: QueryValue[Operand | None], argument: Argument[Operand]) -> Predicate: ...

    @overload
    def not_equal(self, argument: Argument[T]) -> Predicate: ...

    def not_equal(self, argument: ArgumentInfo) -> Predicate:
        return self._compare("not-equal", argument)

    def contains(
        self: QueryValue[str] | QueryValue[str | None], argument: Argument[str]
    ) -> Predicate:
        return self._compare("contains", argument)

    def starts(
        self: QueryValue[str] | QueryValue[str | None], argument: Argument[str]
    ) -> Predicate:
        return self._compare("starts-with", argument)

    def ends(self: QueryValue[str] | QueryValue[str | None], argument: Argument[str]) -> Predicate:
        return self._compare("ends-with", argument)

    def literal(self, value: T) -> Predicate:
        self.scope.check()
        literal = canonical_literal(value)
        if not isinstance(literal, (bool, int, float, str)):
            raise AuthoringError("Query constants must be non-null canonical scalars")
        return Predicate._of(self.column.eq_value(literal), self.scope)

    def null(self, value: bool = True) -> Predicate:
        self.scope.check()
        return Predicate._of(self.column.is_null(value), self.scope)

    def order(self, direction: Literal["asc", "desc"] = "asc") -> Order:
        self.scope.check()
        if direction not in ("asc", "desc"):
            raise AuthoringError("Invalid ordering direction")
        return Order._of(self.column.order(direction), self.scope)


def _scope_of(values: Sequence[Predicate], what: str) -> QueryScope:
    if not values:
        raise AuthoringError(f"{what} needs at least one condition")
    scope = values[0].scope
    if any(item.scope is not scope for item in values):
        raise AuthoringError("Predicate belongs to another query scope")
    return scope


def AllOf(*values: Predicate) -> Predicate:
    """True when every condition is true; conditions nest without limit."""
    scope = _scope_of(values, "AllOf")
    return Predicate._of(QueryAllOfState(tuple(item.state for item in values)), scope)


def AnyOf(*values: Predicate) -> Predicate:
    """True when at least one condition is true."""
    scope = _scope_of(values, "AnyOf")
    return Predicate._of(QueryAnyOfState(tuple(item.state for item in values)), scope)


def Not(value: Predicate) -> Predicate:
    """True when the condition is false."""
    return Predicate._of(QueryNotState(value.state), value.scope)


class Row:
    def __init__(self, schema: type[Schema], raw: QueryRow, scope: QueryScope) -> None:
        self.schema, self.raw, self.scope = schema, raw, scope

    def relevance(self) -> Literal["relevance"]:
        self.scope.check()
        return "relevance"

    def field(self, value: Field[T]) -> QueryValue[T]:
        self.scope.check()
        self.require(value)
        return QueryValue._of(self.raw.column(value.reference()), self.scope)

    def require(self, value: FieldInfo) -> None:
        if value.owner is not self.schema:
            raise AuthoringError("Query field belongs to another source")

    def follow(self, field: FieldInfo, target: type[Schema]) -> Row:
        self.scope.check()
        self.require(field)
        return Row(target, self.raw.follow(field.reference(), schema_ref(target)), self.scope)

    def reverse(self, field: FieldInfo) -> Row:
        self.scope.check()
        if field.owner is None:
            raise AuthoringError("Reverse relationship field must have an owner")
        return Row(
            field.owner, self.raw.reverse(field.reference(), schema_ref(field.owner)), self.scope
        )


def predicates(
    configure: Callable[[Row, Arguments], Sequence[Predicate]],
    schema: type[Schema],
    row: QueryRow,
    declaration: type[Parameters] | None,
) -> tuple[QueryPredicateState, ...]:
    scope = QueryScope(declaration)
    try:
        values = configure(Row(schema, row, scope), Arguments(scope))
        if any(item.scope is not scope for item in values):
            raise AuthoringError("Predicate belongs to another query scope")
        return tuple(item.state for item in values)
    finally:
        scope.active = False


def ordering(
    configure: Callable[[Row], Sequence[Order]], schema: type[Schema], row: QueryRow
) -> tuple[QueryOrderState, ...]:
    scope = QueryScope(None)
    try:
        values = configure(Row(schema, row, scope))
        if any(item.scope is not scope for item in values):
            raise AuthoringError("Ordering belongs to another query scope")
        return tuple(item.state for item in values)
    finally:
        scope.active = False
