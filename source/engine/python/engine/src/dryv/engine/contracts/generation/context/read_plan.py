"""The read and write behind an operation as typed context, for packs that render a query.

Each model mirrors one plan model in `persistence.py` field for field. A canonical value is its
JSON text under `<name>_json`, and a named map is a list of `{name, value}` entries.
"""

from __future__ import annotations

from typing import Literal

from dryv.engine.contracts.generation.context.common import ContextModel, NameContext


class ReadPlanFailureContext(ContextModel):
    ref: str | None
    code: str
    message: str
    status: int


class ReadPlanNamedContext(ContextModel):
    name: str
    names: NameContext
    value: str


class ReadPlanRuleContext(ContextModel):
    kind: Literal["literal", "context", "compare", "arithmetic", "logical", "not", "now"]
    operator: str
    context: str
    path: list[str]
    value_json: str | None
    children: list[ReadPlanRuleContext]


class ReadPlanJoinContext(ContextModel):
    source_field: str
    target_field: str


class ReadPlanStepContext(ContextModel):
    source: str
    target: str
    source_field: str
    source_names: NameContext
    target_field: str
    target_names: NameContext
    many: bool
    nullable: bool
    matches: list[ReadPlanJoinContext]


class ReadPlanColumnContext(ContextModel):
    path: list[ReadPlanStepContext]
    field: str
    names: NameContext


class ReadPlanPredicateContext(ContextModel):
    """One condition; `all`, `any` and `not` carry `items` and no column."""

    column: ReadPlanColumnContext | None
    operator: str
    parameter: str | None
    constant_json: str | None
    is_null: bool
    items: list[ReadPlanPredicateContext]


class ReadPlanOrderContext(ContextModel):
    column: ReadPlanColumnContext
    direction: str


class ReadPlanSelectionContext(ContextModel):
    rule: ReadPlanRuleContext | None
    name: str
    names: NameContext
    kind: Literal["field", "related", "count", "aggregate", "exists", "expression"]
    function: Literal["sum", "min", "max", "average"] | None
    target_field: str | None
    target_names: NameContext | None
    column: ReadPlanColumnContext | None
    path: list[ReadPlanStepContext]
    select: list[ReadPlanSelectionContext]
    order: list[ReadPlanOrderContext]
    where: list[ReadPlanPredicateContext]


class QueryResultContext(ContextModel):
    """Selection lineage of a named result, including uses outside operations."""

    query: str
    root: str
    selection_path: list[str]
    cardinality: Literal["many", "zero-or-one", "one"]
    select: list[ReadPlanSelectionContext]


class ReadPlanSourceContext(ContextModel):
    kind: Literal["input", "policy", "literal", "uuid", "now", "default", "increment"]
    name: str
    policy: str
    value_json: str | None


class ReadPlanParameterContext(ContextModel):
    name: str
    names: NameContext
    source: ReadPlanSourceContext
    optional: bool
    match_empty: bool
    array: bool


class ReadPlanPageContext(ContextModel):
    limit: str
    offset: str
    max_limit: int
    default_limit: int | None


class ReadPlanPagesContext(ContextModel):
    page: str
    size: str
    max_size: int
    default_size: int | None


class ReadPlanKeysetContext(ContextModel):
    limit: str
    after: str
    max_limit: int
    default_limit: int | None


class ReadPlanDynamicInputContext(ContextModel):
    parameter: str
    fields: list[str]
    field_names: list[NameContext]


class ReadPlanDynamicContext(ContextModel):
    sort: ReadPlanDynamicInputContext | None
    search: ReadPlanDynamicInputContext | None
    select: ReadPlanDynamicInputContext | None


class ReadPlanSearchOrderContext(ContextModel):
    name: str
    kind: Literal["field", "relevance"]
    field: str | None
    direction: Literal["asc", "desc"]


class ReadPlanFullTextContext(ContextModel):
    parameter: str
    fields: list[str]
    facets: list[ReadPlanNamedContext]
    sort: str | None
    orders: list[ReadPlanSearchOrderContext]


class ReadPlanAssignmentContext(ContextModel):
    field: str
    source: ReadPlanSourceContext


class ReadPlanWriteContext(ContextModel):
    """The write behind an operation: `create`, `update` or `delete` of `root`."""

    root: str
    kind: str
    select: list[ReadPlanAssignmentContext]
    set: list[ReadPlanAssignmentContext]
    returning: list[ReadPlanSelectionContext]
    envelope: str | None
    missing: ReadPlanFailureContext | None
    conflict_key: list[str]
    conflict_updates: list[str]
    on_conflict: Literal["ignore", "update"] | None
    batch_input: str | None
    on_missing: Literal["succeed"] | None
    live_marker: str | None


class ReadPlanQueryContext(ContextModel):
    """The read of `root`: what it keeps, returns, orders and bounds."""

    full_text: ReadPlanFullTextContext | None
    rules: list[ReadPlanRuleContext]
    root: str
    parameters: list[ReadPlanParameterContext]
    where: list[ReadPlanPredicateContext]
    select: list[ReadPlanSelectionContext]
    order: list[ReadPlanOrderContext]
    many: bool
    group_by: list[ReadPlanColumnContext]
    distinct: bool
    page: ReadPlanPageContext | None
    keyset: ReadPlanKeysetContext | None
    pages: ReadPlanPagesContext | None
    most: int | None
    # How the read pages: by `offset`, by page number (`pages`) or after a cursor (`keyset`).
    paging: Literal["keyset", "offset", "pages"] | None
    dynamic: ReadPlanDynamicContext | None
    # How an output schema's fields name the read's results; empty when the read returns them bare.
    envelope: list[ReadPlanNamedContext]
    missing: ReadPlanFailureContext | None


for _model in tuple(globals().values()):
    if isinstance(_model, type) and issubclass(_model, ContextModel) and _model is not ContextModel:
        _model.model_rebuild()
