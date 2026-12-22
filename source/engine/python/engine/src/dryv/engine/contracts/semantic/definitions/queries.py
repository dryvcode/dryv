from __future__ import annotations

from typing import Annotated, ClassVar, Literal, TypeAlias

from pydantic import Field, model_validator

from dryv.engine.contracts.semantic.foundation.common import (
    ContractModel,
    RoledMetadata,
)
from dryv.engine.contracts.semantic.foundation.refs import (
    ExpressionRef,
    FeatureRef,
    GroupRef,
    PropertyRef,
    QueryRef,
    SchemaFieldRef,
    SchemaRef,
    ValueRef,
)
from dryv.engine.contracts.semantic.foundation.roles import QUERY_ROLES

TEXT_MATCH_OPERATORS = frozenset({"contains", "starts-with", "ends-with"})


class QueryRelation(ContractModel):
    field: SchemaFieldRef
    direction: Literal["forward", "reverse"]


class QueryColumn(ContractModel):
    path: list[QueryRelation] = Field(default_factory=list)
    field: SchemaFieldRef


class QueryParameter(ContractModel):
    value: PropertyRef
    optional: bool = False
    # What a filter does when an optional value is not sent: no filtering (also the meaning of
    # omission), match records whose column is empty, or refuse the request.
    absent: Literal["skip", "empty", "require"] | None = None
    # A list of the property: the value `in` and `not-in` compare a column with.
    array: Literal[True] | None = None


class QueryComparison(ContractModel):
    kind: Literal["comparison"]
    column: QueryColumn
    operator: Literal[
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
    parameter: str | None = Field(default=None, min_length=1)
    constant: bool | int | float | str | None = None
    """A fixed value to compare with, instead of a parameter. Only `equal` and `not-equal` take one,
    so a read can be pinned to a state (a status, a flag) that no caller can override."""

    @model_validator(mode="after")
    def parameter_xor_constant(self) -> QueryComparison:
        if (self.parameter is None) == (self.constant is None):
            raise ValueError("a comparison names exactly one of parameter and constant")
        if self.constant is not None and self.operator not in ("equal", "not-equal"):
            raise ValueError("a constant comparison must use the equal or not-equal operator")
        return self


LIST_OPERATORS = frozenset({"in", "not-in"})


class QueryNullCheck(ContractModel):
    kind: Literal["null"]
    column: QueryColumn
    is_null: bool = True


class QueryAllOf(ContractModel):
    """True when every nested condition is true."""

    kind: Literal["all"]
    items: list[QueryPredicate] = Field(min_length=1)


class QueryAnyOf(ContractModel):
    """True when at least one nested condition is true."""

    kind: Literal["any"]
    items: list[QueryPredicate] = Field(min_length=1)


class QueryNot(ContractModel):
    """True when the nested condition is false."""

    kind: Literal["not"]
    item: QueryPredicate


QueryPredicate: TypeAlias = Annotated[
    QueryComparison | QueryNullCheck | QueryAllOf | QueryAnyOf | QueryNot,
    Field(discriminator="kind"),
]
QueryAllOf.model_rebuild()
QueryAnyOf.model_rebuild()
QueryNot.model_rebuild()


def leaf_conditions(items: list[QueryPredicate]) -> list[QueryComparison | QueryNullCheck]:
    """Every comparison and null check in a condition tree, in reading order."""
    leaves: list[QueryComparison | QueryNullCheck] = []
    for item in items:
        if isinstance(item, QueryAllOf | QueryAnyOf):
            leaves.extend(leaf_conditions(item.items))
        elif isinstance(item, QueryNot):
            leaves.extend(leaf_conditions([item.item]))
        else:
            leaves.append(item)
    return leaves


class QueryOrder(ContractModel):
    column: QueryColumn
    direction: Literal["asc", "desc"]


class QueryFieldSelection(ContractModel):
    kind: Literal["field"]
    column: QueryColumn


class QueryExpressionSelection(ContractModel):
    kind: Literal["expression"]
    rule: ExpressionRef
    value: ValueRef


class QueryRelatedSelection(ContractModel):
    kind: Literal["related"]
    path: list[QueryRelation] = Field(min_length=1)
    select: dict[str, QuerySelection] = Field(min_length=1)
    order: list[QueryOrder] = Field(default_factory=list)


class QueryCountSelection(ContractModel):
    """Count the records at the end of a path; with no path, the rows of each group of a grouped read."""

    kind: Literal["count"]
    path: list[QueryRelation] = Field(default_factory=list)
    value: PropertyRef
    where: list[QueryPredicate] = Field(default_factory=list)


class QueryAggregateSelection(ContractModel):
    """A sum, minimum, maximum or average of one field over the records at the end of a path.

    `value` is the property of the result: a number for `sum` and `average`, the field's own
    property for `min` and `max`. The result is empty when no record matches.
    """

    kind: Literal["aggregate"]
    function: Literal["sum", "min", "max", "average"]
    path: list[QueryRelation] = Field(default_factory=list)
    field: SchemaFieldRef
    value: PropertyRef
    where: list[QueryPredicate] = Field(default_factory=list)


class QueryExistsSelection(ContractModel):
    """Whether any record at the end of a path matches. `value` is a boolean property."""

    kind: Literal["exists"]
    path: list[QueryRelation] = Field(min_length=1)
    value: PropertyRef
    where: list[QueryPredicate] = Field(default_factory=list)


QuerySelection: TypeAlias = Annotated[
    QueryFieldSelection
    | QueryRelatedSelection
    | QueryCountSelection
    | QueryAggregateSelection
    | QueryExistsSelection
    | QueryExpressionSelection,
    Field(discriminator="kind"),
]
QueryRelatedSelection.model_rebuild()


class QueryPage(ContractModel):
    """Offset paging. `default_limit` is the page size when the caller sends none."""

    limit: str = Field(min_length=1)
    offset: str = Field(min_length=1)
    max_limit: int = Field(gt=0)
    default_limit: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def default_within_maximum(self) -> QueryPage:
        if self.default_limit is not None and self.default_limit > self.max_limit:
            raise ValueError("default_limit cannot exceed max_limit")
        return self


class QueryPages(ContractModel):
    """Paging by page number: `page` (counted from 1) and `size` name integer parameters.

    `max_size` is the most rows a page holds; `default_size` is the page size when the caller sends
    none, and a missing page is the first. The result may carry the total, the page count and the
    page and size that were used.
    """

    page: str = Field(min_length=1)
    size: str = Field(min_length=1)
    max_size: int = Field(gt=0)
    default_size: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def default_within_maximum(self) -> QueryPages:
        if self.default_size is not None and self.default_size > self.max_size:
            raise ValueError("default_size cannot exceed max_size")
        return self


class QueryKeyset(ContractModel):
    """Keyset paging: the rows after a cursor, in the query's order.

    The primary key, ascending, completes the order where the declared columns tie, and empty
    values sort last. `after` is one optional string parameter carrying an opaque cursor that
    belongs to the criteria it was issued for; none means the first page.
    """

    limit: str = Field(min_length=1)
    after: str = Field(min_length=1)
    max_limit: int = Field(gt=0)
    default_limit: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def default_within_maximum(self) -> QueryKeyset:
        if self.default_limit is not None and self.default_limit > self.max_limit:
            raise ValueError("default_limit cannot exceed max_limit")
        return self


class FullTextSearch(ContractModel):
    """Match the text input against the named fields. Count facets before paging."""

    parameter: str = Field(min_length=1)
    fields: list[SchemaFieldRef] = Field(min_length=1)
    facets: dict[str, SchemaFieldRef] = Field(default_factory=dict)
    sort: str | None = Field(default=None, min_length=1)
    orders: dict[str, QueryOrder | Literal["relevance"]] = Field(default_factory=dict)


class QueryDynamicInput(ContractModel):
    """One input a caller sends to shape a read, and the root fields it may name."""

    parameter: str = Field(min_length=1)
    fields: list[SchemaFieldRef] = Field(min_length=1)


class QueryDynamic(ContractModel):
    """What a caller may choose at request time, each from a listed set of root fields.

    `sort` is one text input: a field name, or `-` and a field name for descending. `search` is
    one text input matched against its fields. `select` is a list of field names the result keeps.
    A missing input leaves the read as declared. This is separate from `full_text`, which ranks.
    """

    sort: QueryDynamicInput | None = None
    search: QueryDynamicInput | None = None
    select: QueryDynamicInput | None = None

    @model_validator(mode="after")
    def at_least_one(self) -> QueryDynamic:
        if self.sort is None and self.search is None and self.select is None:
            raise ValueError("dynamic names at least one of sort, search or select")
        return self


class Query(RoledMetadata):
    """A named read over authored storage relations, independent of any SQL dialect."""

    role_words: ClassVar[frozenset[str]] = QUERY_ROLES

    # A planning hint about the work one run does. It never replaces `most`, paging or access.
    cost: Literal["cheap", "costly"] | None = None
    group: GroupRef
    feature: FeatureRef | None = None
    # One abstract parent over the same root. A base supplies parameters, rules, filters, order and
    # paging and has no selection; the child writes the selection and the cardinality.
    extends: QueryRef | None = None
    abstract: bool = False
    root: SchemaRef
    rules: list[ExpressionRef] = Field(default_factory=list)
    parameters: dict[str, QueryParameter] = Field(default_factory=dict)
    where: list[QueryPredicate] = Field(default_factory=list)
    select: dict[str, QuerySelection] = Field(default_factory=dict)
    cardinality: Literal["many", "zero-or-one"] = "many"
    order: list[QueryOrder] = Field(default_factory=list)
    page: QueryPage | None = None
    keyset: QueryKeyset | None = None
    pages: QueryPages | None = None
    # The most rows an unpaged read of many rows returns; a paged read is bounded by its limit.
    most: int | None = Field(default=None, gt=0)
    dynamic: QueryDynamic | None = None
    full_text: FullTextSearch | None = None
    include_deleted: bool = False
    # One row per distinct combination of these root fields. The selection is then these fields and
    # count or aggregate selections with no path, which summarise each group.
    group_by: list[QueryColumn] | None = Field(default=None, min_length=1)
    # Each distinct row of the selection once; the selection is plain fields.
    distinct: bool = False

    @model_validator(mode="after")
    def selection_unless_base(self) -> Query:
        if self.abstract and self.select:
            raise ValueError("an abstract query is a base and selects nothing; its children do")
        if not self.abstract and not self.select:
            raise ValueError("a query selects at least one output")
        return self

    @model_validator(mode="after")
    def one_paging_mode(self) -> Query:
        if sum(item is not None for item in (self.page, self.keyset, self.pages)) > 1:
            raise ValueError("a query pages by offset, by keyset or by page number, not by several")
        return self


class QueryResultSource(ContractModel):
    query: QueryRef
    selection_path: list[str] = Field(default_factory=list)
