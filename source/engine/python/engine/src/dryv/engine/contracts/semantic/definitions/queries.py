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


class QueryComparison(ContractModel):
    kind: Literal["comparison"]
    column: QueryColumn
    operator: Literal[
        "equal",
        "less-than",
        "less-than-or-equal",
        "greater-than",
        "greater-than-or-equal",
        "prefix",
    ]
    parameter: str | None = Field(default=None, min_length=1)
    constant: bool | int | float | str | None = None
    """A fixed value to compare with, instead of a parameter. Only `equal` takes one, so a read can be pinned
    to a state (a status, a flag) that no caller can override."""

    @model_validator(mode="after")
    def parameter_xor_constant(self) -> QueryComparison:
        if (self.parameter is None) == (self.constant is None):
            raise ValueError("a comparison names exactly one of parameter and constant")
        if self.constant is not None and self.operator != "equal":
            raise ValueError("a constant comparison must use the equal operator")
        return self


class QueryNullCheck(ContractModel):
    kind: Literal["null"]
    column: QueryColumn
    is_null: bool = True


QueryPredicate: TypeAlias = Annotated[QueryComparison | QueryNullCheck, Field(discriminator="kind")]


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
    kind: Literal["count"]
    path: list[QueryRelation] = Field(min_length=1)
    value: PropertyRef
    where: list[QueryPredicate] = Field(default_factory=list)


QuerySelection: TypeAlias = Annotated[
    QueryFieldSelection | QueryRelatedSelection | QueryCountSelection | QueryExpressionSelection,
    Field(discriminator="kind"),
]
QueryRelatedSelection.model_rebuild()


class QueryPage(ContractModel):
    limit: str = Field(min_length=1)
    offset: str = Field(min_length=1)
    max_limit: int = Field(gt=0)


class QueryKeyset(ContractModel):
    """Keyset paging: the rows after a cursor, in the query's order.

    The primary key, ascending, completes the order where the declared columns tie, and empty
    values sort last. `after` is one optional string parameter carrying an opaque cursor that
    belongs to the criteria it was issued for; none means the first page.
    """

    limit: str = Field(min_length=1)
    after: str = Field(min_length=1)
    max_limit: int = Field(gt=0)


class FullTextSearch(ContractModel):
    """Match the text input against the named fields. Count facets before paging."""

    parameter: str = Field(min_length=1)
    fields: list[SchemaFieldRef] = Field(min_length=1)
    facets: dict[str, SchemaFieldRef] = Field(default_factory=dict)
    sort: str | None = Field(default=None, min_length=1)
    orders: dict[str, QueryOrder | Literal["relevance"]] = Field(default_factory=dict)


class Query(RoledMetadata):
    """A named read over authored storage relations, independent of any SQL dialect."""

    role_words: ClassVar[frozenset[str]] = frozenset({"lookup", "report", "search", "export"})

    group: GroupRef
    feature: FeatureRef | None = None
    root: SchemaRef
    rules: list[ExpressionRef] = Field(default_factory=list)
    parameters: dict[str, QueryParameter] = Field(default_factory=dict)
    where: list[QueryPredicate] = Field(default_factory=list)
    select: dict[str, QuerySelection] = Field(min_length=1)
    cardinality: Literal["many", "zero-or-one"]
    order: list[QueryOrder] = Field(default_factory=list)
    page: QueryPage | None = None
    keyset: QueryKeyset | None = None
    full_text: FullTextSearch | None = None
    include_deleted: bool = False

    @model_validator(mode="after")
    def one_paging_mode(self) -> Query:
        if self.page is not None and self.keyset is not None:
            raise ValueError("a query pages by offset or by keyset, not both")
        return self


class QueryResultSource(ContractModel):
    query: QueryRef
    selection_path: list[str] = Field(default_factory=list)
