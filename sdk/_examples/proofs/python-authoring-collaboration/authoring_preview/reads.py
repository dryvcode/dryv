"""Typed read shapes lower to existing read selections, never extra schemas."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import ClassVar, Generic, Self, TypeVar, cast, overload

import dryv_author as author
from dryv_author.queries import QueryRow, ReadQuery
from dryv_author.state import (
    QueryFieldSelectionState,
    QueryOrderState,
    QueryPredicateState,
    QuerySelectionState,
)

from .contexts import Context
from .contracts import Computation, Expression
from .foundation import Field, FieldInfo, Property, Schema, schema_ref
from .query.contracts import (
    Arguments,
    Order,
    Parameter,
    ParameterInfo,
    Parameters,
    Predicate,
    Row,
    ordering,
    parameters,
    predicates,
)

T = TypeVar("T")
S = TypeVar("S", bound="Shape")
C = TypeVar("C", bound=Context)


class Shape:
    shape_source: ClassVar[ShapeSource | None] = None

    def __new__(cls) -> Self:
        raise TypeError("Read shapes are declarations, not records")


class Member:
    def __init__(self) -> None:
        self.owner: type[Shape] | None = None
        self.name = ""

    def __set_name__(self, owner: type[Shape], name: str) -> None:
        if self.owner is not None:
            raise author.AuthoringError("Read shape member cannot be reused")
        self.owner, self.name = owner, name


class Column(Member, Generic[T]):
    def __init__(self, field: Field[T]) -> None:
        super().__init__()
        self.field = field


class Related(Member, Generic[S]):
    def __init__(self, field: FieldInfo, target: type[S], *, reverse: bool = False) -> None:
        super().__init__()
        self.field, self.target = field, target
        self.reverse = reverse
        self.ordering: Callable[[Row], Sequence[Order]] | None = None

    def order(self, configure: Callable[[Row], Sequence[Order]]) -> Self:
        self.ordering = configure
        return self


class Computed(Member, Generic[T]):
    def __init__(self, rule: Computation[C, T]) -> None:
        super().__init__()
        self.rule = rule.ref
        self.output = rule.output


class Count(Member):
    def __init__(
        self,
        field: FieldInfo,
        target: type[Schema],
        value: Property[int],
        *,
        reverse: bool,
        where: Callable[[Row, Arguments], Sequence[Predicate]] | None = None,
    ) -> None:
        super().__init__()
        self.field, self.target, self.value = field, target, value
        self.reverse, self.where = reverse, where


def computed(rule: Computation[C, T]) -> Computed[T]:
    return Computed(rule)


def reverse(field: FieldInfo, target: type[S]) -> Related[S]:
    return Related(field, target, reverse=True)


def count(
    field: FieldInfo,
    *,
    target: type[Schema],
    value: Property[int],
    reverse: bool = False,
    where: Callable[[Row, Arguments], Sequence[Predicate]] | None = None,
) -> Count:
    return Count(field, target, value, reverse=reverse, where=where)


def column(field: Field[T]) -> Column[T]:
    return Column(field)


def related(field: FieldInfo, target: type[S]) -> Related[S]:
    return Related(field, target)


@dataclass(frozen=True)
class ShapeSource:
    schema: type[Schema]


def shape(*, source: type[Schema]) -> Callable[[type[S]], type[S]]:
    def decorate(value: type[S]) -> type[S]:
        if value.__bases__ != (Shape,):
            raise author.AuthoringError("Read shapes require a direct Shape subclass")
        if "shape_source" in vars(value):
            raise author.AuthoringError("Read shape is already configured")
        # Class inspection and metadata attachment are the parsing boundary.
        value.shape_source = ShapeSource(source)
        return value

    return decorate


def source_of(value: type[Shape]) -> type[Schema]:
    source = vars(value).get("shape_source")
    if not isinstance(source, ShapeSource):
        raise author.AuthoringError("Read shape needs an explicit source")
    return source.schema


def selection(
    row: QueryRow,
    value: type[Shape],
    seen: frozenset[type[Shape]] = frozenset(),
    declaration: type[Parameters] | None = None,
) -> dict[str, QuerySelectionState]:
    if value in seen:
        raise author.AuthoringError("Recursive read shapes are unsupported")
    source = source_of(value)
    if row.schema.ref() != schema_ref(source).ref():
        raise author.AuthoringError("Read shape belongs to a different source")
    result: dict[str, QuerySelectionState] = {}
    for name, member in vars(value).items():
        if isinstance(member, Column):
            field: FieldInfo = cast(Column[object], member).field
            require_field(field, source)
            result[name] = QueryFieldSelectionState(row.column(field.reference()).state)
        elif isinstance(member, Computed):
            computation = cast(Computed[object], member)
            result[name] = row.compute(computation.rule, computation.output.ref)
        elif isinstance(member, Count):
            require_field(member.field, member.target if member.reverse else source)
            child = (
                row.reverse(member.field.reference(), schema_ref(member.target))
                if member.reverse
                else row.follow(member.field.reference(), schema_ref(member.target))
            )
            callback = member.where
            if callback is None:
                result[name] = child.count(member.value.ref)
            else:

                def filtered(
                    local: QueryRow,
                    configured: Callable[[Row, Arguments], Sequence[Predicate]] = callback,
                    target_schema: type[Schema] = member.target,
                ) -> tuple[QueryPredicateState, ...]:
                    return predicates(configured, target_schema, local, declaration)

                result[name] = child.count(member.value.ref, where=filtered)
        elif isinstance(member, Related):
            relation = cast(Related[Shape], member)
            field = relation.field
            target = source_of(relation.target)
            require_field(field, target if relation.reverse else source)
            child = (
                row.reverse(field.reference(), schema_ref(target))
                if relation.reverse
                else row.follow(field.reference(), schema_ref(target))
            )

            def nested(
                row: QueryRow, target_shape: type[Shape] = relation.target
            ) -> dict[str, QuerySelectionState]:
                return selection(row, target_shape, seen | {value}, declaration)

            order_callback = relation.ordering
            if order_callback is None:
                result[name] = child.select(nested)
            else:

                def related_order(
                    local: QueryRow,
                    configured: Callable[[Row], Sequence[Order]] = order_callback,
                    target_schema: type[Schema] = target,
                ) -> tuple[QueryOrderState, ...]:
                    return ordering(configured, target_schema, local)

                result[name] = child.select(nested, order=related_order)
    if not result:
        raise author.AuthoringError("Read shape must select fields")
    return result


def require_field(field: FieldInfo, source: type[Schema]) -> None:
    if field.owner is not source:
        raise author.AuthoringError("Read field belongs to a different source")


class Read:
    def __init__(self, schema: type[Schema]) -> None:
        self.schema = schema
        self.raw: ReadQuery = author.read_query(schema_ref(schema))
        self.parameters: type[Parameters] | None = None
        self.pagination: str | None = None

    @overload
    def select(self, shape: type[Shape], /) -> Read: ...

    @overload
    def select(self, *fields: FieldInfo) -> Read: ...

    def select(self, *fields: FieldInfo | type[Shape]) -> Read:
        if len(fields) == 1 and isinstance(fields[0], type):
            target = fields[0]
            self.raw.select(lambda row: selection(row, target, declaration=self.parameters))
        else:
            selected: dict[str, QuerySelectionState] = {}
            for field in fields:
                if isinstance(field, type):
                    raise author.AuthoringError(
                        "A read shape cannot be mixed with field selections"
                    )
                require_field(field, self.schema)
                if field.name in selected:
                    raise author.AuthoringError("Duplicate read output name")
                selected[field.name] = QueryFieldSelectionState(
                    QueryRow(schema_ref(self.schema)).column(field.reference()).state
                )
            if not selected:
                raise author.AuthoringError("Read must select fields")
            self.raw.select(lambda row: selected)
        return self

    def params(self, value: type[Parameters]) -> Read:
        if self.parameters is not None:
            raise author.AuthoringError("Query parameters are already configured")
        declared = parameters(value)
        self.raw.params(
            {name: item.reference() for name, item in declared.items()},
            optional=tuple(name for name, item in declared.items() if item.optional),
        )
        self.parameters = value
        return self

    def where(self, configure: Callable[[Row, Arguments], Sequence[Predicate]]) -> Read:
        self.raw.where(lambda row, _: predicates(configure, self.schema, row, self.parameters))
        return self

    def order(self, configure: Callable[[Row], Sequence[Order]]) -> Read:
        self.raw.order_by(lambda row: ordering(configure, self.schema, row))
        return self

    def parameter(self, value: Parameter[T]) -> str:
        if value.owner is not self.parameters or value.owner is None:
            raise author.AuthoringError("Pagination parameter belongs to another declaration")
        return value.name

    def page(self, *, limit: Parameter[int], offset: Parameter[int], maximum: int) -> Read:
        if self.pagination is not None:
            raise author.AuthoringError("Configure one pagination strategy")
        if isinstance(maximum, bool) or maximum <= 0:
            raise author.AuthoringError("Pagination maximum must be positive")
        if limit is offset:
            raise author.AuthoringError("Limit and offset must use different parameters")
        self.raw.page(limit=self.parameter(limit), offset=self.parameter(offset), max_limit=maximum)
        self.pagination = "offset"
        return self

    def keyset(
        self, *, limit: Parameter[int], after: tuple[ParameterInfo, ...], maximum: int
    ) -> Read:
        if self.pagination is not None:
            raise author.AuthoringError("Configure one pagination strategy")
        if isinstance(maximum, bool) or maximum <= 0 or not after:
            raise author.AuthoringError(
                "Keyset pagination needs positive maximum and cursor parameters"
            )
        if len({item.name for item in after}) != len(after):
            raise author.AuthoringError("Duplicate cursor parameters")
        if any(item.owner is not self.parameters or not item.optional for item in after):
            raise author.AuthoringError(
                "Cursor parameters must be optional and belong to this query"
            )
        self.raw.keyset(
            limit=self.parameter(limit), after=tuple(item.name for item in after), max_limit=maximum
        )
        self.pagination = "keyset"
        return self

    def zero_or_one(self) -> Read:
        self.raw.zero_or_one()
        return self

    def rules(self, *rules: Expression[C]) -> Read:
        self.raw.rules(*(rule.ref for rule in rules))
        return self
