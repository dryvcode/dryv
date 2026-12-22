"""Typed read shapes lower to existing read selections, never extra schemas."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from copy import copy
from dataclasses import dataclass
from typing import Any, ClassVar, Generic, Literal, Self, TypeVar, cast, overload

from dryv.author.contracts import (
    QueryComparisonState,
    QueryDynamicInputState,
    QueryDynamicState,
    QueryFieldSelectionState,
    QueryFullTextState,
    QueryOperator,
    QueryOrderState,
    QueryPredicateState,
    QuerySelectionState,
)
from dryv.author.contracts.foundation.metadata import KindChoice
from dryv.author.contracts.foundation.roles import CostRole
from dryv.author.modules.behavior.handles import (
    Computation,
    Expression,
    ObjectComputation,
    PolicyValue,
    ReadHandle,
)
from dryv.author.modules.foundation.contexts import Context, ObjectSlot, slots
from dryv.author.modules.foundation.core import AuthoringError, Ref
from dryv.author.modules.foundation.metadata import explanation_kind
from dryv.author.modules.foundation.property import Property
from dryv.author.modules.persistence.envelope import ReadEnvelope
from dryv.author.modules.persistence.found import FoundParameter
from dryv.author.modules.persistence.queries import QueryRow, ReadQuery, read_query
from dryv.author.modules.persistence.query import (
    Arguments,
    Order,
    Parameter,
    ParameterInfo,
    Parameters,
    Predicate,
    QueryScope,
    Row,
    ordering,
    parameters,
    predicates,
)
from dryv.author.modules.schema.fields import (
    Field,
    FieldInfo,
    ProjectionSchema,
    Schema,
    fields_of,
    schema_ref,
)

T = TypeVar("T")
S = TypeVar("S", bound="Shape")
C = TypeVar("C", bound=Context)
ComputedSchema = TypeVar("ComputedSchema", bound=Schema)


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
            raise AuthoringError("Read shape member cannot be reused")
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


class ComputedMember(Member):
    def __init__(self, rule: Ref, context: type[Context], sources: tuple[FieldInfo, ...]) -> None:
        super().__init__()
        self.rule = rule
        self.context = context
        self.sources = sources

    def reference(self) -> Ref:
        raise NotImplementedError


class Computed(ComputedMember, Generic[T]):
    def __init__(self, rule: Computation[C, T]) -> None:
        if not isinstance(rule, Computation):
            raise AuthoringError("Computed selections require a property computation declaration")
        super().__init__(rule.ref, rule.context, rule._sources)
        self.output = rule.output

    def reference(self) -> Ref:
        return self.output.ref


class ObjectComputed(ComputedMember, Generic[ComputedSchema]):
    def __init__(self, rule: ObjectComputation[C, ComputedSchema]) -> None:
        if not isinstance(rule, ObjectComputation):
            raise AuthoringError("Object selections require a schema computation declaration")
        super().__init__(rule.ref, rule.context, rule._sources)
        self.output = rule.output

    def reference(self) -> Ref:
        return schema_ref(self.output)


class Count(Member):
    def __init__(
        self,
        field: FieldInfo | None,
        target: type[Schema] | None,
        value: Property[int],
        *,
        reverse: bool,
        where: Callable[[Row, Arguments], Sequence[Predicate]] | None = None,
    ) -> None:
        super().__init__()
        self.field, self.target, self.value = field, target, value
        self.reverse, self.where = reverse, where


class AggregateMember(Member):
    """A sum, minimum, maximum or average of one field over the records of a relation."""

    def __init__(
        self,
        function: Literal["sum", "min", "max", "average"],
        field: FieldInfo | None,
        target: type[Schema] | None,
        of: FieldInfo,
        value: Property[T],
        *,
        reverse: bool,
        where: Callable[[Row, Arguments], Sequence[Predicate]] | None,
    ) -> None:
        super().__init__()
        self.function: Literal["sum", "min", "max", "average"] = function
        self.field, self.target, self.of = field, target, of
        self.value, self.reverse, self.where = value, reverse, where


class ExistsMember(Member):
    """Whether any record of a relation matches."""

    def __init__(
        self,
        field: FieldInfo,
        target: type[Schema],
        value: Property[bool],
        *,
        reverse: bool,
        where: Callable[[Row, Arguments], Sequence[Predicate]] | None,
    ) -> None:
        super().__init__()
        self.field, self.target, self.value = field, target, value
        self.reverse, self.where = reverse, where


@overload
def computed(rule: Computation[C, T]) -> Computed[T]: ...


@overload
def computed(rule: ObjectComputation[C, ComputedSchema]) -> ObjectComputed[ComputedSchema]: ...


def computed(
    rule: Computation[C, T] | ObjectComputation[C, ComputedSchema],
) -> Computed[T] | ObjectComputed[ComputedSchema]:
    return ObjectComputed(rule) if isinstance(rule, ObjectComputation) else Computed(rule)


def reverse(field: FieldInfo, target: type[S]) -> Related[S]:
    return Related(field, target, reverse=True)


def count(
    field: FieldInfo | None = None,
    *,
    target: type[Schema] | None = None,
    value: Property[int],
    reverse: bool = False,
    where: Callable[[Row, Arguments], Sequence[Predicate]] | None = None,
) -> Count:
    return Count(field, target, value, reverse=reverse, where=where)


def _aggregate(
    function: Literal["sum", "min", "max", "average"],
    field: FieldInfo | None,
    target: type[Schema] | None,
    of: FieldInfo,
    value: Property[T],
    reverse: bool,
    where: Callable[[Row, Arguments], Sequence[Predicate]] | None,
) -> AggregateMember:
    if (field is None) != (target is None) and field is not None:
        raise AuthoringError("A related aggregate names its target schema")
    if target is not None and of.owner is not target:
        raise AuthoringError("The aggregated field belongs to another schema")
    return AggregateMember(function, field, target, of, value, reverse=reverse, where=where)


def Sum(
    field: FieldInfo | None = None,
    *,
    target: type[Schema] | None = None,
    of: FieldInfo,
    value: Property[T],
    reverse: bool = False,
    where: Callable[[Row, Arguments], Sequence[Predicate]] | None = None,
) -> AggregateMember:
    """The sum of `of` over the records `field` reaches; empty when none match."""
    return _aggregate("sum", field, target, of, value, reverse, where)


def Average(
    field: FieldInfo | None = None,
    *,
    target: type[Schema] | None = None,
    of: FieldInfo,
    value: Property[T],
    reverse: bool = False,
    where: Callable[[Row, Arguments], Sequence[Predicate]] | None = None,
) -> AggregateMember:
    """The average of `of` over the records `field` reaches; empty when none match."""
    return _aggregate("average", field, target, of, value, reverse, where)


def Min(
    field: FieldInfo | None = None,
    *,
    target: type[Schema] | None = None,
    of: FieldInfo,
    value: Property[T],
    reverse: bool = False,
    where: Callable[[Row, Arguments], Sequence[Predicate]] | None = None,
) -> AggregateMember:
    """The smallest `of`; `value` is the field's own property."""
    return _aggregate("min", field, target, of, value, reverse, where)


def Max(
    field: FieldInfo | None = None,
    *,
    target: type[Schema] | None = None,
    of: FieldInfo,
    value: Property[T],
    reverse: bool = False,
    where: Callable[[Row, Arguments], Sequence[Predicate]] | None = None,
) -> AggregateMember:
    """The largest `of`; `value` is the field's own property."""
    return _aggregate("max", field, target, of, value, reverse, where)


def Exists(
    field: FieldInfo,
    *,
    target: type[Schema],
    value: Property[bool],
    reverse: bool = False,
    where: Callable[[Row, Arguments], Sequence[Predicate]] | None = None,
) -> ExistsMember:
    """True when at least one record `field` reaches matches."""
    return ExistsMember(field, target, value, reverse=reverse, where=where)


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
            raise AuthoringError("Read shapes require a direct Shape subclass")
        if "shape_source" in vars(value):
            raise AuthoringError("Read shape is already configured")
        # Class inspection and metadata attachment are the parsing boundary.
        value.shape_source = ShapeSource(source)
        return value

    return decorate


def source_of(value: type[Shape]) -> type[Schema]:
    source = vars(value).get("shape_source")
    if not isinstance(source, ShapeSource):
        raise AuthoringError("Read shape needs an explicit source")
    return source.schema


def selection(
    row: QueryRow,
    value: type[Shape],
    seen: frozenset[type[Shape]] = frozenset(),
    declaration: type[Parameters] | None = None,
) -> dict[str, QuerySelectionState]:
    if value in seen:
        raise AuthoringError("Recursive read shapes are unsupported")
    source = source_of(value)
    if row.schema.ref() != schema_ref(source).ref():
        raise AuthoringError("Read shape belongs to a different source")
    result: dict[str, QuerySelectionState] = {}
    for name, member in vars(value).items():
        if isinstance(member, Column):
            field: FieldInfo = cast(Column[object], member).field
            require_field(field, source)
            result[name] = QueryFieldSelectionState(row.column(field.reference()).state)
        elif isinstance(member, ComputedMember):
            require_expression_source(member.context, member.sources, source)
            result[name] = row.compute(member.rule, member.reference())
        elif isinstance(member, Count | AggregateMember) and member.field is None:
            raise AuthoringError(
                "A count or aggregate with no relation summarises a group: use Read.group"
            )
        elif isinstance(member, Count | AggregateMember | ExistsMember):
            assert member.field is not None and member.target is not None
            require_field(member.field, member.target if member.reverse else source)
            child = (
                row.reverse(member.field.reference(), schema_ref(member.target))
                if member.reverse
                else row.follow(member.field.reference(), schema_ref(member.target))
            )
            callback = member.where

            def filtered(
                local: QueryRow,
                configured: Callable[[Row, Arguments], Sequence[Predicate]] | None = callback,
                target_schema: type[Schema] = member.target,
            ) -> tuple[QueryPredicateState, ...]:
                if configured is None:
                    return ()
                return predicates(configured, target_schema, local, declaration)

            where = None if callback is None else filtered
            if isinstance(member, AggregateMember):
                result[name] = child.aggregate(
                    member.function, member.of.reference(), member.value.ref, where=where
                )
            elif isinstance(member, ExistsMember):
                result[name] = child.exists(member.value.ref, where=where)
            else:
                result[name] = child.count(member.value.ref, where=where)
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
        raise AuthoringError("Read shape must select fields")
    return result


def require_field(field: FieldInfo, source: type[Schema]) -> None:
    if field.owner is not source:
        raise AuthoringError("Read field belongs to a different source")


def require_expression_source(
    context: type[Context], sources: tuple[FieldInfo, ...], source: type[Schema]
) -> None:
    for slot in slots(context).values():
        if (
            slot.name in {"record", "schema"}
            and isinstance(slot, ObjectSlot)
            and (isinstance(slot.schema, ProjectionSchema) or not issubclass(source, slot.schema))
        ):
            raise AuthoringError("Read expression context belongs to a different schema")
    if any(field.owner not in source.__mro__ for field in sources):
        raise AuthoringError("Read expression source belongs to a different schema")


class Read:
    Envelope = ReadEnvelope

    def __init__(self, schema: type[Schema]) -> None:
        self.schema = schema
        self.raw: ReadQuery = read_query(schema_ref(schema))
        self.parameters: type[Parameters] | None = None
        self._found: type[Parameters] | None = None
        self.owner_parameter: tuple[Parameter[Any], PolicyValue[Any]] | None = None
        self._absent: Literal["skip", "empty", "require"] = "skip"
        self.pagination: str | None = None
        self._result_shape: type[Shape] | None = None
        self._result_fields: tuple[FieldInfo, ...] = ()
        self._parent: Ref | None = None
        self._abstract = False

    def derive(self) -> Read:
        """A new read that starts as this one; the two change independently."""
        clone = copy(self)
        clone.raw = self.raw.derive()
        return clone

    @overload
    def select(self, shape: type[Shape], /) -> Read: ...

    @overload
    def select(self, *fields: FieldInfo) -> Read: ...

    def select(self, *fields: FieldInfo | type[Shape]) -> Read:
        if self._abstract:
            raise AuthoringError("An abstract read selects nothing; its children do")
        if len(fields) == 1 and isinstance(fields[0], type):
            target = fields[0]
            self.raw.select(lambda row: selection(row, target, declaration=self.parameters))
            self._result_shape = target
            self._result_fields = ()
        else:
            selected: dict[str, QuerySelectionState] = {}
            for field in fields:
                if isinstance(field, type):
                    raise AuthoringError("A read shape cannot be mixed with field selections")
                require_field(field, self.schema)
                if field.name in selected:
                    raise AuthoringError("Duplicate read output name")
                selected[field.name] = QueryFieldSelectionState(
                    QueryRow(schema_ref(self.schema)).column(field.reference()).state
                )
            if not selected:
                raise AuthoringError("Read must select fields")
            self.raw.select(lambda row: selected)
            self._result_shape = None
            self._result_fields = tuple(item for item in fields if not isinstance(item, type))
        return self

    @property
    def selects(self) -> bool:
        """Whether the read already says what it returns."""
        return bool(self.raw._select) or self._abstract

    def select_projection(self, rows: type[Schema]) -> Read:
        """Return the fields of a projection of this read's schema, each under its own name."""
        if rows is self.schema or issubclass(self.schema, rows):
            raise AuthoringError(
                f"{rows.__name__} is the schema being read, not a projection of it; "
                "write a projection as the rows"
            )
        selected: dict[str, QuerySelectionState] = {}
        for name, field in fields_of(rows).items():
            origin: FieldInfo | None = field
            while origin is not None and not (
                origin.owner is not None and issubclass(self.schema, origin.owner)
            ):
                origin = origin.source
            if origin is None:
                raise AuthoringError(
                    f"{rows.__name__}.{name} is not a field of {self.schema.__name__}; "
                    "a read without select returns a projection of its own schema"
                )
            selected[name] = QueryFieldSelectionState(
                QueryRow(schema_ref(self.schema)).column(origin.reference()).state
            )
        if not selected:
            raise AuthoringError("Read must select fields")
        self.raw.select(lambda row: selected)
        return self

    def cost(self, value: CostRole) -> Read:
        """How much this read costs to run: `CHEAP` or `COSTLY`."""
        self.raw.cost(value)
        return self

    def tags(self, *values: str) -> Read:
        self.raw.tags(*values)
        return self

    def roles(self, *values: str) -> Read:
        self.raw.roles(*values)
        return self

    def notes(self, kind: KindChoice, text: str) -> Read:
        self.raw.notes(explanation_kind(kind), text)
        return self

    def abstract(self) -> Read:
        """Make this read a base: shared parameters, filters, order and paging, and no selection."""
        if self._result_shape is not None or self._result_fields:
            raise AuthoringError("An abstract read selects nothing; its children do")
        self._abstract = True
        self.raw.base(self._parent, abstract=True)
        return self

    def extends(self, parent: ReadHandle) -> Read:
        """Extend one abstract read over the same schema; its parameters are this read's too."""
        declaration = parent._declaration
        if declaration is None or not declaration._abstract:
            raise AuthoringError("A read extends a registered abstract read")
        if declaration.schema is not self.schema:
            raise AuthoringError("A read extends a base that reads the same schema")
        if self.parameters is not None:
            raise AuthoringError(
                "Declare the parameters in the base; a child uses them as they are"
            )
        self._parent = parent.ref
        self.parameters = declaration.parameters
        self.raw.base(parent.ref, abstract=self._abstract)
        return self

    def group(self, *fields: FieldInfo, **summaries: Count | AggregateMember) -> Read:
        """One row per distinct combination of `fields`, with a summary of each group.

        `Read(Draft).group(Draft.status, drafts=count(value=Total), latest=Max(of=Draft.updated_at, value=Instant))`
        selects `status`, `drafts` and `latest`.
        """
        if not fields:
            raise AuthoringError("A group needs at least one field")
        row = QueryRow(schema_ref(self.schema))
        selected: dict[str, QuerySelectionState] = {}
        columns = []
        for field in fields:
            require_field(field, self.schema)
            if field.name in selected:
                raise AuthoringError("Group by each field once")
            column = row.column(field.reference()).state
            columns.append(column)
            selected[field.name] = QueryFieldSelectionState(column)
        for name, member in summaries.items():
            if name in selected:
                raise AuthoringError(f"The summary {name!r} repeats a group field name")
            if member.field is not None:
                raise AuthoringError(
                    f"{name!r} reaches a relation; a group summary counts or aggregates the group"
                )
            callback = member.where

            def filtered(
                local: QueryRow,
                configured: Callable[[Row, Arguments], Sequence[Predicate]] | None = callback,
            ) -> tuple[QueryPredicateState, ...]:
                if configured is None:
                    return ()
                return predicates(configured, self.schema, local, self.parameters)

            where = None if callback is None else filtered
            if isinstance(member, AggregateMember):
                require_field(member.of, self.schema)
                selected[name] = row.aggregate(
                    member.function, member.of.reference(), member.value.ref, where=where
                )
            else:
                selected[name] = row.count(member.value.ref, where=where)
        self.raw.select(lambda _: selected)
        self.raw.group_by(columns)
        self._result_shape = None
        self._result_fields = tuple(fields)
        return self

    def distinct(self, *fields: FieldInfo) -> Read:
        """The distinct values of `fields`, each combination once."""
        if not fields:
            raise AuthoringError("Distinct needs at least one field")
        self.select(*fields)
        self.raw.distinct()
        return self

    def include_deleted(self) -> Read:
        """Also read records marked deleted."""
        self.raw.include_deleted()
        return self

    def owned(self) -> Read:
        """Restrict a derived read to one direct owner supplied by a guaranteed policy."""
        from dryv.author.modules.persistence.storage import _with_class_words, schema_facets

        if self.owner_parameter is not None:
            raise AuthoringError("This read already has an owner")
        owners = [
            owner
            for base in self.schema.__mro__
            if base is not Schema
            and issubclass(base, Schema)
            and (owner := _with_class_words(base, schema_facets(base)).owner) is not None
        ]
        if len(owners) != 1 or isinstance(owners[0], tuple) or owners[0].value is None:
            raise AuthoringError("owned() needs one direct Owner(field, policy value)")
        declared, value = owners[0].field, owners[0].value
        # Inherited descriptors are rebound on lookup. The declaration and its
        # bound field share a spec, but the query must use the concrete schema.
        field = fields_of(self.schema).get(declared.name)
        if (
            field is None
            or declared.owner not in self.schema.__mro__
            or field.spec is not declared.spec
            or field.spec.to_state().ref != value.slot.reference().ref()
        ):
            raise AuthoringError("The owner field must match the policy value")
        parameter = Parameter(value.slot.value)
        type("OwnerParameters", (Parameters,), {field.name: parameter})
        derived = self.derive()
        derived.owner_parameter = (parameter, value)
        derived.sync_parameters()
        column = QueryRow(schema_ref(self.schema)).column(field.reference()).state
        derived.raw.add_conditions(
            (QueryComparisonState(column=column, operator="equal", parameter=field.name),)
        )
        return derived

    def params(self, value: type[Parameters]) -> Read:
        if self.parameters is not None:
            raise AuthoringError("Query parameters are already configured")
        self.parameters = value
        self.sync_parameters()
        return self

    def where(self, configure: Callable[[Row, Arguments], Sequence[Predicate]]) -> Read:
        """A new read with these conditions added; every condition, here or by `find`, must hold.

        This read is unchanged, so one base can branch into many reads.
        """
        derived = self.derive()
        derived.raw.where(
            lambda row, _: predicates(configure, derived.schema, row, derived.parameters)
        )
        return derived

    def all_parameters(self) -> dict[str, ParameterInfo]:
        """The declared parameters and the ones `find` derived."""
        declared = {} if self.parameters is None else parameters(self.parameters)
        found = {} if self._found is None else parameters(self._found)
        if declared.keys() & found.keys():
            raise AuthoringError(
                f"find derives {sorted(declared.keys() & found.keys())}, which the read declares too"
            )
        if self.owner_parameter is not None:
            parameter, _ = self.owner_parameter
            if parameter.name in declared or parameter.name in found:
                raise AuthoringError(f"Owner parameter {parameter.name!r} is already bound")
            declared[parameter.name] = parameter
        return {**declared, **found}

    def sync_parameters(self) -> None:
        merged = self.all_parameters()
        self.raw.params(
            {name: item.reference() for name, item in merged.items()},
            optional=tuple(name for name, item in merged.items() if item.optional),
            absent={name: item.absent for name, item in merged.items() if item.absent},
            arrays=tuple(name for name, item in merged.items() if item.array),
        )

    def absent(self, value: Literal["skip", "empty", "require"]) -> Read:
        """What the filters `find` derives do when their value is not sent; `skip` unless set."""
        if value not in ("skip", "empty", "require"):
            raise AuthoringError("absent is skip, empty or require")
        self._absent = value
        for item in () if self._found is None else parameters(self._found).values():
            item.absent = value
        self.sync_parameters()
        return self

    def find(self, projection: type[Schema]) -> Read:
        """Filter by what a FIND projection lets a caller ask.

        Each input field of the projection stands for one operator on one field of the read's
        schema (`title`, `title_contains`, ...). It becomes an optional parameter of the same name
        and one condition; a filter the caller leaves out is skipped.
        """
        if self._found is not None:
            raise AuthoringError("A read is derived from one FIND projection")
        mapping: dict[str, tuple[str, str]] | None = getattr(projection, "__dryv_find__", None)
        if not mapping:
            raise AuthoringError(
                f"find takes a FIND projection with filters; {projection.__name__} has none"
            )
        roots = fields_of(self.schema)
        members: dict[str, FoundParameter] = {}
        derived: list[QueryPredicateState] = []
        for name, (source_name, operator) in mapping.items():
            source = roots.get(source_name)
            if source is None:
                raise AuthoringError(
                    f"{projection.__name__} filters {source_name!r}, which is not a field of "
                    f"{self.schema.__name__}"
                )
            value = source.spec.to_state().ref
            if value is None:
                raise AuthoringError(f"{source_name!r} has no value type to filter by")
            members[name] = FoundParameter(value, self._absent, array=operator in ("in", "not-in"))
            column = QueryRow(schema_ref(self.schema)).column(source.reference()).state
            derived.append(
                QueryComparisonState(
                    column=column, operator=cast("QueryOperator", operator), parameter=name
                )
            )
        self._found = type("Found", (Parameters,), members)
        self.sync_parameters()
        self.raw.add_conditions(derived)
        return self

    def order(self, configure: Callable[[Row], Sequence[Order]]) -> Read:
        """A new read with this order; this read is unchanged."""
        derived = self.derive()
        derived.raw.order_by(lambda row: ordering(configure, derived.schema, row))
        return derived

    def parameter(self, value: Parameter[T]) -> str:
        if value.owner is not self.parameters or value.owner is None:
            raise AuthoringError("Query parameter belongs to another declaration")
        return value.name

    def full_text(
        self,
        parameter: Parameter[str],
        *fields: FieldInfo,
        facets: Mapping[str, FieldInfo] | None = None,
        sort: Parameter[T] | None = None,
        orders: Callable[[Row], Mapping[str, Order | Literal["relevance"]]] | None = None,
    ) -> Read:
        """Match root text and count visible facet values before keyset paging."""
        if not fields:
            raise AuthoringError("Full-text search needs at least one field")
        if (sort is None) != (orders is None):
            raise AuthoringError("Supply sort and orders together")
        buckets = facets or {}
        for field in (*fields, *buckets.values()):
            require_field(field, self.schema)
        choices: dict[str, QueryOrderState | Literal["relevance"]] = {}
        if orders is not None:
            scope = QueryScope(None)
            try:
                row = Row(self.schema, QueryRow(schema_ref(self.schema)), scope)
                for name, item in orders(row).items():
                    if item == "relevance":
                        choices[name] = "relevance"
                    elif isinstance(item, Order) and item.scope is scope:
                        choices[name] = item.state
                    else:
                        raise AuthoringError("Search order belongs to another query scope")
            finally:
                scope.active = False
        self.raw.full_text(
            QueryFullTextState(
                parameter=self.parameter(parameter),
                fields=tuple(field.reference() for field in fields),
                facets={name: field.reference() for name, field in buckets.items()},
                sort=None if sort is None else self.parameter(sort),
                orders=choices,
            )
        )
        return self

    def most(self, rows: int) -> Read:
        """The most rows an unpaged read of many rows returns; a paged read has its own limits."""
        if isinstance(rows, bool) or rows <= 0:
            raise AuthoringError("most is a positive number of rows")
        derived = self.derive()
        derived.raw.most(rows)
        return derived

    def dynamic(
        self,
        *,
        sort: tuple[Parameter[str], tuple[FieldInfo, ...]] | None = None,
        search: tuple[Parameter[str], tuple[FieldInfo, ...]] | None = None,
        select: tuple[Parameter[str], tuple[FieldInfo, ...]] | None = None,
    ) -> Read:
        """Let the caller choose at request time, each from the root fields listed.

        `sort` is one optional text input (`field` or `-field`), `search` an optional text
        input matched against its fields, `select` an optional list input of field names the
        result keeps. A missing input leaves the read as declared.
        """
        if sort is None and search is None and select is None:
            raise AuthoringError("dynamic takes at least one of sort, search or select")

        def built(
            item: tuple[Parameter[str], tuple[FieldInfo, ...]] | None,
        ) -> QueryDynamicInputState | None:
            if item is None:
                return None
            parameter, fields = item
            if not fields:
                raise AuthoringError("A dynamic input lists at least one field")
            for field in fields:
                require_field(field, self.schema)
            return QueryDynamicInputState(
                self.parameter(parameter), tuple(field.reference() for field in fields)
            )

        self.raw.dynamic(QueryDynamicState(built(sort), built(search), built(select)))
        return self

    def page(
        self,
        *,
        limit: Parameter[int],
        offset: Parameter[int],
        maximum: int,
        default: int | None = None,
    ) -> Read:
        if self.pagination is not None:
            raise AuthoringError("Configure one pagination strategy")
        if isinstance(maximum, bool) or maximum <= 0:
            raise AuthoringError("Pagination maximum must be positive")
        if limit is offset:
            raise AuthoringError("Limit and offset must use different parameters")
        self._check_default(default, maximum, limit)
        self.raw.page(
            limit=self.parameter(limit),
            offset=self.parameter(offset),
            max_limit=maximum,
            default_limit=default,
        )
        self.pagination = "offset"
        return self

    def keyset(
        self,
        *,
        limit: Parameter[int],
        after: Parameter[str],
        maximum: int,
        default: int | None = None,
    ) -> Read:
        if self.pagination is not None:
            raise AuthoringError("Configure one pagination strategy")
        if isinstance(maximum, bool) or maximum <= 0:
            raise AuthoringError("Keyset pagination needs a positive maximum")
        if after.owner is not self.parameters or not after.optional:
            raise AuthoringError("The cursor parameter must be optional and belong to this query")
        self._check_default(default, maximum, limit)
        self.raw.keyset(
            limit=self.parameter(limit), after=after.name, max_limit=maximum, default_limit=default
        )
        self.pagination = "keyset"
        return self

    def pages(
        self,
        *,
        page: Parameter[int],
        size: Parameter[int],
        maximum: int,
        default: int | None = None,
    ) -> Read:
        """Page by page number, counted from 1; a missing page is the first."""
        if self.pagination is not None:
            raise AuthoringError("Configure one pagination strategy")
        if isinstance(maximum, bool) or maximum <= 0:
            raise AuthoringError("Pagination maximum must be positive")
        if page is size:
            raise AuthoringError("Page and size must use different parameters")
        self._check_default(default, maximum, size)
        self.raw.pages(
            page=self.parameter(page),
            size=self.parameter(size),
            max_size=maximum,
            default_size=default,
        )
        self.pagination = "pages"
        return self

    @staticmethod
    def _check_default(default: int | None, maximum: int, limit: Parameter[int]) -> None:
        if default is None:
            return
        if isinstance(default, bool) or not 0 < default <= maximum:
            raise AuthoringError("The default page size is positive and at most the maximum")
        if not limit.optional:
            raise AuthoringError("A default page size needs an optional limit parameter")

    def zero_or_one(self) -> Read:
        self.raw.zero_or_one()
        return self

    def rules(self, *rules: Expression[C]) -> Read:
        for rule in rules:
            require_expression_source(rule.context, rule._sources, self.schema)
        self.raw.rules(*(rule.ref for rule in rules))
        return self
