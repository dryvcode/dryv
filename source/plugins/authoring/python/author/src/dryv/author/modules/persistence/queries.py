"""Author named reads using semantic schema and field handles."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from copy import copy
from dataclasses import dataclass
from typing import Literal, Self, TypeAlias

from dryv.author.contracts import (
    PROPERTY_KINDS,
    DeclRef,
    QueryAggregateSelectionState,
    QueryColumnState,
    QueryComparisonState,
    QueryCountSelectionState,
    QueryDynamicState,
    QueryExistsSelectionState,
    QueryExpressionSelectionState,
    QueryFieldSelectionState,
    QueryFullTextState,
    QueryKeysetState,
    QueryNullState,
    QueryOperator,
    QueryOrderState,
    QueryPagesState,
    QueryPageState,
    QueryParameterState,
    QueryPredicateState,
    QueryRelatedSelectionState,
    QueryRelationState,
    QuerySelectionState,
    QueryState,
    SchemaFieldRefState,
)
from dryv.author.modules.foundation.core import (
    AuthoringError,
    Declaration,
    MetadataMixin,
    Ref,
    SchemaRef,
    as_decl_ref,
)


@dataclass(frozen=True, slots=True)
class QueryArgument:
    name: str


@dataclass(frozen=True, slots=True)
class QueryColumn:
    state: QueryColumnState

    def compare(self, operator: QueryOperator, argument: QueryArgument) -> QueryComparisonState:
        return QueryComparisonState(self.state, operator, argument.name)

    def eq(self, argument: QueryArgument) -> QueryComparisonState:
        return self.compare("equal", argument)

    def eq_value(self, value: bool | int | float | str) -> QueryComparisonState:
        """Compare with a fixed value instead of a parameter, so no caller can change it."""
        return QueryComparisonState(self.state, "equal", None, value)

    def is_null(self, value: bool = True) -> QueryNullState:
        return QueryNullState(self.state, value)

    def order(self, direction: Literal["asc", "desc"]) -> QueryOrderState:
        return QueryOrderState(self.state, direction)


Selection: TypeAlias = Mapping[str, QueryColumn | QuerySelectionState]
Selector: TypeAlias = Callable[["QueryRow"], Selection]


def _selection(values: Selection) -> dict[str, QuerySelectionState]:
    return {
        name: QueryFieldSelectionState(value.state) if isinstance(value, QueryColumn) else value
        for name, value in values.items()
    }


@dataclass(frozen=True, slots=True)
class QueryRow:
    schema: SchemaRef
    path: tuple[QueryRelationState, ...] = ()

    def column(self, field: SchemaFieldRefState) -> QueryColumn:
        return QueryColumn(QueryColumnState(self.path, field))

    def compute(self, rule: Ref, value: Ref) -> QueryExpressionSelectionState:
        if self.path:
            raise ValueError("Compute inside the related selection local callback")
        return QueryExpressionSelectionState(
            rule=as_decl_ref(rule, frozenset({"expression"}), "query expression"), value=value.ref()
        )

    def follow(self, field: SchemaFieldRefState, target: SchemaRef) -> QueryRow:
        return QueryRow(target, (*self.path, QueryRelationState(field, "forward")))

    def reverse(self, field: SchemaFieldRefState, owner: SchemaRef) -> QueryRow:
        return QueryRow(owner, (*self.path, QueryRelationState(field, "reverse")))

    def select(
        self,
        configure: Selector,
        *,
        order: Callable[[QueryRow], Sequence[QueryOrderState]] | None = None,
    ) -> QueryRelatedSelectionState:
        row = QueryRow(self.schema)
        return QueryRelatedSelectionState(
            self.path, _selection(configure(row)), () if order is None else tuple(order(row))
        )

    def aggregate(
        self,
        function: Literal["sum", "min", "max", "average"],
        field: SchemaFieldRefState,
        value: Ref,
        *,
        where: Callable[[QueryRow], Sequence[QueryPredicateState]] | None = None,
    ) -> QueryAggregateSelectionState:
        return QueryAggregateSelectionState(
            self.path,
            function,
            field,
            as_decl_ref(value, PROPERTY_KINDS, "aggregate property"),
            () if where is None else tuple(where(QueryRow(self.schema))),
        )

    def exists(
        self,
        value: Ref,
        *,
        where: Callable[[QueryRow], Sequence[QueryPredicateState]] | None = None,
    ) -> QueryExistsSelectionState:
        return QueryExistsSelectionState(
            self.path,
            as_decl_ref(value, PROPERTY_KINDS, "exists property"),
            () if where is None else tuple(where(QueryRow(self.schema))),
        )

    def count(
        self,
        value: Ref,
        *,
        where: Callable[[QueryRow], Sequence[QueryPredicateState]] | None = None,
    ) -> QueryCountSelectionState:
        return QueryCountSelectionState(
            self.path,
            as_decl_ref(value, PROPERTY_KINDS, "count property"),
            () if where is None else tuple(where(QueryRow(self.schema))),
        )


class ReadQuery(Declaration, MetadataMixin):
    _rules: tuple[DeclRef, ...]

    def rules(self, *values: Ref) -> Self:
        self._rules = tuple(
            as_decl_ref(value, frozenset({"expression"}), "query rule") for value in values
        )
        return self

    def __init__(self, root: SchemaRef) -> None:
        super().__init__("query")
        self._tags = ()
        self._roles = ()
        self._explanations = []
        self._rules = ()
        self._row = QueryRow(root)
        self._parameters: dict[str, QueryParameterState] = {}
        self._where: tuple[QueryPredicateState, ...] = ()
        self._select: dict[str, QuerySelectionState] = {}
        self._order: tuple[QueryOrderState, ...] = ()
        self._cardinality: Literal["many", "zero-or-one"] = "many"
        self._page: QueryPageState | None = None
        self._include_deleted: Literal[True] | None = None
        self._keyset: QueryKeysetState | None = None
        self._pages: QueryPagesState | None = None
        self._dynamic: QueryDynamicState | None = None
        self._most: int | None = None
        self._full_text: QueryFullTextState | None = None
        self._group_by: tuple[QueryColumnState, ...] | None = None
        self._distinct: Literal[True] | None = None
        self._parent: DeclRef | None = None
        self._abstract = False

    def derive(self) -> Self:
        """An unregistered copy with its own identity; changing it never touches this query."""
        clone = copy(self)
        Declaration.__init__(clone, "query")
        clone._explanations = list(self._explanations)
        clone._parameters = dict(self._parameters)
        clone._select = dict(self._select)
        return clone

    def full_text(self, value: QueryFullTextState) -> Self:
        if self._full_text is not None:
            raise AuthoringError("Configure full-text search only once")
        self._full_text = value
        return self

    def group_by(self, columns: Sequence[QueryColumnState]) -> Self:
        """One row per distinct combination of these root fields."""
        if self._group_by is not None:
            raise AuthoringError("Group a read only once")
        if not columns:
            raise AuthoringError("A group needs at least one field")
        self._group_by = tuple(columns)
        return self

    def base(self, parent: Ref | None, *, abstract: bool) -> Self:
        """Record the one abstract parent over the same root, and whether this read is itself a base."""
        self._parent = (
            None if parent is None else as_decl_ref(parent, frozenset({"query"}), "read parent")
        )
        self._abstract = abstract
        return self

    def distinct(self) -> Self:
        """Each distinct row of the selection once."""
        self._distinct = True
        return self

    def include_deleted(self) -> Self:
        self._include_deleted = True
        return self

    def params(
        self,
        values: Mapping[str, Ref],
        *,
        optional: Sequence[str] = (),
        absent: Mapping[str, Literal["skip", "empty", "require"]] | None = None,
        arrays: Sequence[str] = (),
    ) -> Self:
        self._parameters = {
            name: QueryParameterState(
                as_decl_ref(value, PROPERTY_KINDS, "query parameter"),
                name in optional,
                None if absent is None else absent.get(name),
                True if name in arrays else None,
            )
            for name, value in values.items()
        }
        return self

    def where(
        self,
        configure: Callable[[QueryRow, Mapping[str, QueryArgument]], Sequence[QueryPredicateState]],
    ) -> Self:
        self._where = (
            *self._where,
            *configure(self._row, {name: QueryArgument(name) for name in self._parameters}),
        )
        return self

    def add_conditions(self, predicates: Sequence[QueryPredicateState]) -> Self:
        """Add conditions to the ones already written."""
        self._where = (*self._where, *predicates)
        return self

    def select(self, configure: Selector) -> Self:
        self._select = _selection(configure(self._row))
        return self

    def select_with_params(
        self, configure: Callable[[QueryRow, Mapping[str, QueryArgument]], Selection]
    ) -> Self:
        self._select = _selection(
            configure(self._row, {name: QueryArgument(name) for name in self._parameters})
        )
        return self

    def order_by(self, configure: Callable[[QueryRow], Sequence[QueryOrderState]]) -> Self:
        self._order = tuple(configure(self._row))
        return self

    def page(
        self, *, limit: str, offset: str, max_limit: int, default_limit: int | None = None
    ) -> Self:
        self._page = QueryPageState(limit, offset, max_limit, default_limit)
        return self

    def most(self, value: int) -> Self:
        """Bound an unpaged read of many rows."""
        self._most = value
        return self

    def dynamic(self, value: QueryDynamicState) -> Self:
        """Let the caller sort, search and select at request time."""
        self._dynamic = value
        return self

    def pages(
        self, *, page: str, size: str, max_size: int, default_size: int | None = None
    ) -> Self:
        """Page by page number, counted from 1."""
        self._pages = QueryPagesState(page, size, max_size, default_size)
        return self

    def keyset(
        self, *, limit: str, after: str, max_limit: int, default_limit: int | None = None
    ) -> Self:
        """Page by keyset: rows after an opaque cursor, in the declared order."""
        self._keyset = QueryKeysetState(limit, after, max_limit, default_limit)
        return self

    def zero_or_one(self) -> Self:
        self._cardinality = "zero-or-one"
        return self

    def to_state(self) -> QueryState:
        return QueryState(
            self._row.schema.ref(),
            self._parameters,
            self._where,
            self._select,
            self._cardinality,
            self._order,
            self._page,
            self._owner_group(),
            self._owner_feature(),
            rules=self._rules,
            keyset=self._keyset,
            pages=self._pages,
            dynamic=self._dynamic,
            most=self._most,
            full_text=self._full_text,
            include_deleted=self._include_deleted,
            group_by=self._group_by,
            distinct=self._distinct,
            extends=self._parent,
            abstract=True if self._abstract else None,
            tags=self._metadata_tags(),
            roles=self._metadata_roles(),
            notes=self._metadata_explanations(),
        )


def read_query(root: SchemaRef) -> ReadQuery:
    return ReadQuery(root)
