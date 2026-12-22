"""Typed authored persistence read contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, TypeAlias

from dryv.author.contracts.foundation.common import DeclRef, NoteState, SchemaFieldRefState


@dataclass(frozen=True, slots=True)
class QueryRelationState:
    field: SchemaFieldRefState
    direction: Literal["forward", "reverse"]


@dataclass(frozen=True, slots=True)
class QueryColumnState:
    path: tuple[QueryRelationState, ...]
    field: SchemaFieldRefState


QueryOperator: TypeAlias = Literal[
    "equal",
    "less-than",
    "less-than-or-equal",
    "greater-than",
    "greater-than-or-equal",
    "not-equal",
    "contains",
    "starts-with",
    "ends-with",
    "in",
    "not-in",
]


@dataclass(frozen=True, slots=True)
class QueryComparisonState:
    column: QueryColumnState
    operator: QueryOperator
    parameter: str | None = None
    constant: bool | int | float | str | None = None
    kind: Literal["comparison"] = "comparison"


@dataclass(frozen=True, slots=True)
class QueryNullState:
    column: QueryColumnState
    is_null: bool
    kind: Literal["null"] = "null"


@dataclass(frozen=True, slots=True)
class QueryAllOfState:
    items: tuple[QueryPredicateState, ...]
    kind: Literal["all"] = "all"


@dataclass(frozen=True, slots=True)
class QueryAnyOfState:
    items: tuple[QueryPredicateState, ...]
    kind: Literal["any"] = "any"


@dataclass(frozen=True, slots=True)
class QueryNotState:
    item: QueryPredicateState
    kind: Literal["not"] = "not"


QueryPredicateState: TypeAlias = (
    QueryComparisonState | QueryNullState | QueryAllOfState | QueryAnyOfState | QueryNotState
)


@dataclass(frozen=True, slots=True)
class QueryOrderState:
    column: QueryColumnState
    direction: Literal["asc", "desc"]


@dataclass(frozen=True, slots=True)
class QueryFieldSelectionState:
    column: QueryColumnState
    kind: Literal["field"] = "field"


@dataclass(frozen=True, slots=True)
class QueryRelatedSelectionState:
    path: tuple[QueryRelationState, ...]
    select: dict[str, QuerySelectionState]
    order: tuple[QueryOrderState, ...]
    kind: Literal["related"] = "related"


@dataclass(frozen=True, slots=True)
class QueryCountSelectionState:
    path: tuple[QueryRelationState, ...]
    value: DeclRef
    where: tuple[QueryPredicateState, ...]
    kind: Literal["count"] = "count"


@dataclass(frozen=True, slots=True)
class QueryAggregateSelectionState:
    path: tuple[QueryRelationState, ...]
    function: Literal["sum", "min", "max", "average"]
    field: SchemaFieldRefState
    value: DeclRef
    where: tuple[QueryPredicateState, ...]
    kind: Literal["aggregate"] = "aggregate"


@dataclass(frozen=True, slots=True)
class QueryExistsSelectionState:
    path: tuple[QueryRelationState, ...]
    value: DeclRef
    where: tuple[QueryPredicateState, ...]
    kind: Literal["exists"] = "exists"


@dataclass(frozen=True, slots=True)
class QueryExpressionSelectionState:
    rule: DeclRef
    value: DeclRef
    kind: Literal["expression"] = "expression"


QuerySelectionState: TypeAlias = (
    QueryExpressionSelectionState
    | QueryFieldSelectionState
    | QueryRelatedSelectionState
    | QueryCountSelectionState
    | QueryAggregateSelectionState
    | QueryExistsSelectionState
)


@dataclass(frozen=True, slots=True)
class QueryParameterState:
    value: DeclRef
    optional: bool = False
    absent: Literal["skip", "empty", "require"] | None = None
    # A list of the property, for the in and not-in conditions.
    array: Literal[True] | None = None


@dataclass(frozen=True, slots=True)
class QueryPageState:
    limit: str
    offset: str
    max_limit: int
    default_limit: int | None = None


@dataclass(frozen=True, slots=True)
class QueryPagesState:
    page: str
    size: str
    max_size: int
    default_size: int | None = None


@dataclass(frozen=True, slots=True)
class QueryDynamicInputState:
    parameter: str
    fields: tuple[SchemaFieldRefState, ...]


@dataclass(frozen=True, slots=True)
class QueryDynamicState:
    sort: QueryDynamicInputState | None = None
    search: QueryDynamicInputState | None = None
    select: QueryDynamicInputState | None = None


@dataclass(frozen=True, slots=True)
class QueryKeysetState:
    limit: str
    after: str
    max_limit: int
    default_limit: int | None = None


@dataclass(frozen=True, slots=True)
class QueryFullTextState:
    parameter: str
    fields: tuple[SchemaFieldRefState, ...]
    facets: dict[str, SchemaFieldRefState]
    sort: str | None
    orders: dict[str, QueryOrderState | Literal["relevance"]]


@dataclass(frozen=True, slots=True)
class QueryState:
    root: DeclRef
    parameters: dict[str, QueryParameterState]
    where: tuple[QueryPredicateState, ...]
    select: dict[str, QuerySelectionState]
    cardinality: Literal["many", "zero-or-one"]
    order: tuple[QueryOrderState, ...]
    page: QueryPageState | None
    group: DeclRef | None
    feature: DeclRef | None
    rules: tuple[DeclRef, ...] = ()
    keyset: QueryKeysetState | None = None
    full_text: QueryFullTextState | None = None
    include_deleted: Literal[True] | None = None
    tags: tuple[str, ...] | None = None
    roles: tuple[str, ...] | None = None
    notes: tuple[NoteState, ...] | None = None
    group_by: tuple[QueryColumnState, ...] | None = None
    distinct: Literal[True] | None = None
    extends: DeclRef | None = None
    cost: Literal["cheap", "costly"] | None = None
    abstract: Literal[True] | None = None
    pages: QueryPagesState | None = None
    dynamic: QueryDynamicState | None = None
    most: int | None = None


@dataclass(frozen=True, slots=True)
class QueryResultSourceState:
    query: DeclRef
    selection_path: tuple[str, ...] = ()
