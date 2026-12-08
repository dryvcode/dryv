"""Typed query symbols. Names identify parameters; they never infer value contracts."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Generic, Literal, Self, TypeVar, get_args

import dryv.author as author
from dryv.author.queries import QueryArgument, QueryColumn, QueryRow
from dryv.author.state import QueryOperator, QueryOrderState, QueryPredicateState

from authoring_preview.foundation import Field, FieldInfo, Property, Schema, schema_ref

T = TypeVar("T")


class Parameters:
    def __init_subclass__(cls) -> None:
        if cls.__bases__ != (Parameters,):
            raise author.AuthoringError("Parameters require a direct Parameters subclass")

    def __new__(cls) -> Self:
        raise TypeError("Query parameters are declarations, not records")


class ParameterInfo:
    name: str
    owner: type[Parameters] | None
    optional: bool

    def reference(self) -> author.Ref:
        raise NotImplementedError


class Parameter(ParameterInfo, Generic[T]):
    def __init__(self, value: Property[T], *, optional: bool = False) -> None:
        self.value, self.optional = value, optional
        self.owner: type[Parameters] | None = None
        self.name = ""

    def __set_name__(self, owner: type[Parameters], name: str) -> None:
        if self.owner is not None:
            raise author.AuthoringError("Query parameter cannot be reused")
        self.owner, self.name = owner, name

    def reference(self) -> author.Ref:
        return self.value.ref


def parameters(value: type[Parameters]) -> dict[str, ParameterInfo]:
    if value.__bases__ != (Parameters,):
        raise author.AuthoringError("Parameters require a direct Parameters subclass")
    return {name: item for name, item in vars(value).items() if isinstance(item, ParameterInfo)}


class QueryScope:
    def __init__(self, parameters: type[Parameters] | None) -> None:
        self.parameters = parameters
        self.active = True

    def check(self) -> None:
        if not self.active:
            raise author.AuthoringError("Query symbol escaped its callback scope")


@dataclass(frozen=True)
class Argument(Generic[T]):
    parameter: Parameter[T]
    scope: QueryScope


class Arguments:
    def __init__(self, scope: QueryScope) -> None:
        self.scope = scope

    def field(self, value: Parameter[T]) -> Argument[T]:
        self.scope.check()
        if value.owner is not self.scope.parameters or value.owner is None:
            raise author.AuthoringError("Query parameter belongs to a different declaration")
        return Argument(value, self.scope)


@dataclass(frozen=True)
class Predicate:
    state: QueryPredicateState
    scope: QueryScope

    def __bool__(self) -> bool:
        raise TypeError("Query predicates cannot drive Python control flow")


@dataclass(frozen=True)
class Order:
    state: QueryOrderState
    scope: QueryScope


@dataclass(frozen=True)
class QueryValue(Generic[T]):
    column: QueryColumn
    scope: QueryScope

    def compare(self, operator: QueryOperator, argument: Argument[T]) -> Predicate:
        self.scope.check()
        if operator not in get_args(QueryOperator):
            raise author.AuthoringError("Unsupported canonical query operator")
        if argument.scope is not self.scope:
            raise author.AuthoringError("Query argument belongs to another scope")
        return Predicate(
            self.column.compare(operator, QueryArgument(argument.parameter.name)), self.scope
        )

    def equal(self, argument: Argument[T]) -> Predicate:
        return self.compare("equal", argument)

    def literal(self, value: T) -> Predicate:
        self.scope.check()
        if not isinstance(value, (bool, int, float, str)):
            raise author.AuthoringError("Query constants must be non-null canonical scalars")
        return Predicate(self.column.eq_value(value), self.scope)

    def null(self, value: bool = True) -> Predicate:
        self.scope.check()
        return Predicate(self.column.is_null(value), self.scope)

    def order(self, direction: Literal["asc", "desc"] = "asc") -> Order:
        self.scope.check()
        if direction not in ("asc", "desc"):
            raise author.AuthoringError("Invalid ordering direction")
        return Order(self.column.order(direction), self.scope)


class Row:
    def __init__(self, schema: type[Schema], raw: QueryRow, scope: QueryScope) -> None:
        self.schema, self.raw, self.scope = schema, raw, scope

    def field(self, value: Field[T]) -> QueryValue[T]:
        self.scope.check()
        self.require(value)
        return QueryValue(self.raw.column(value.reference()), self.scope)

    def require(self, value: FieldInfo) -> None:
        if value.owner is not self.schema:
            raise author.AuthoringError("Query field belongs to another source")

    def follow(self, field: FieldInfo, target: type[Schema]) -> Row:
        self.scope.check()
        self.require(field)
        return Row(target, self.raw.follow(field.reference(), schema_ref(target)), self.scope)

    def reverse(self, field: FieldInfo) -> Row:
        self.scope.check()
        if field.owner is None:
            raise author.AuthoringError("Reverse relationship field must have an owner")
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
            raise author.AuthoringError("Predicate belongs to another query scope")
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
            raise author.AuthoringError("Ordering belongs to another query scope")
        return tuple(item.state for item in values)
    finally:
        scope.active = False
