from __future__ import annotations

from typing import Literal, TypeAlias

from pydantic import Field

from dryv.engine.contracts.generation.context.common import ContextModel
from dryv.engine.contracts.generation.value_schema import ValueSchema
from dryv.engine.contracts.semantic.behavior.execution import ExecutionValue
from dryv.engine.contracts.semantic.behavior.operations import EventDelivery, Idempotency
from dryv.engine.contracts.semantic.definitions.hooks import StorageHook
from dryv.engine.contracts.semantic.definitions.properties import TemporalPrecision
from dryv.engine.contracts.semantic.definitions.schemas import Geometry
from dryv.engine.contracts.semantic.definitions.transactions import (
    TransactionStep,
    TransactionValue,
)
from dryv.engine.contracts.semantic.foundation.common import CanonicalValue, ContractModel


class RulePlan(ContractModel):
    kind: Literal[
        "literal",
        "context",
        "compare",
        "arithmetic",
        "logical",
        "not",
        "now",
        "null",
        "empty",
        "text",
    ]
    operator: str = ""
    context: str = ""
    path: list[str] = Field(default_factory=list)
    value: CanonicalValue | None = None
    children: list[RulePlan] = Field(default_factory=list)


class FailurePlan(ContractModel):
    ref: str | None = None
    code: str
    message: str
    status: int


class CheckPlan(ContractModel):
    rule: RulePlan
    failure: FailurePlan


class FieldPlan(ContractModel):
    name: str
    column: str
    column_snake: str
    scalar: Literal[
        "string",
        "uuid",
        "instant",
        "date",
        "integer",
        "float",
        "decimal",
        "boolean",
        "json",
        "schema",
        "geometry",
    ]
    optional: bool = False
    nullable: bool = False
    array: bool = False
    min_items: int | None = None
    max_items: int | None = None
    geometry: Geometry | None = None
    precision: TemporalPrecision | None = None
    schema_id: str | None = None
    default: CanonicalValue | None = None
    min_length: int | None = None
    max_length: int | None = None
    minimum: float | None = None
    maximum: float | None = None
    multiple_of: float | None = None
    patterns: list[str] = Field(default_factory=list)
    allow: list[str] = Field(default_factory=list)
    deny: list[str] = Field(default_factory=list)
    starts: list[str] = Field(default_factory=list)
    ends: list[str] = Field(default_factory=list)
    values: list[CanonicalValue] = Field(default_factory=list)


class SchemaPlan(ContractModel):
    id: str
    namespace: str | None = None
    table: str | None = None
    fields: list[FieldPlan]
    checks: list[CheckPlan] = Field(default_factory=list)


class JoinPairPlan(ContractModel):
    source_field: str
    target_field: str


class PathStepPlan(ContractModel):
    source: str
    target: str
    source_field: str
    target_field: str
    many: bool
    nullable: bool
    matches: list[JoinPairPlan] = Field(default_factory=list)


class ColumnPlan(ContractModel):
    path: list[PathStepPlan] = Field(default_factory=list)
    field: str


class PredicatePlan(ContractModel):
    """One condition. The operators `all`, `any` and `not` have `items` and no column."""

    column: ColumnPlan | None = None
    operator: str
    parameter: str | None = None
    constant: CanonicalValue | None = None
    is_null: bool = True
    items: list[PredicatePlan] = Field(default_factory=list)

    def leaves(self) -> list[PredicatePlan]:
        """The comparisons and null checks under this condition, itself when it is one."""
        if self.operator in ("all", "any", "not"):
            return [leaf for item in self.items for leaf in item.leaves()]
        return [self]


class OrderPlan(ContractModel):
    column: ColumnPlan
    direction: str


class SelectionPlan(ContractModel):
    rule: RulePlan | None = None
    name: str
    kind: Literal["field", "related", "count", "aggregate", "exists", "expression"]
    function: Literal["sum", "min", "max", "average"] | None = None
    target_field: str | None = None
    column: ColumnPlan | None = None
    path: list[PathStepPlan] = Field(default_factory=list)
    select: list[SelectionPlan] = Field(default_factory=list)
    order: list[OrderPlan] = Field(default_factory=list)
    where: list[PredicatePlan] = Field(default_factory=list)


class SourcePlan(ContractModel):
    kind: Literal["input", "policy", "literal", "uuid", "now", "default", "increment"]
    name: str = ""
    policy: str = ""
    value: CanonicalValue | None = None


class ParameterPlan(ContractModel):
    name: str
    source: SourcePlan
    optional: bool
    # Set when an absent value matches records whose column is empty.
    match_empty: bool = False
    # The value is a list, for the in and not-in operators.
    array: bool = False


class PagePlan(ContractModel):
    limit: str
    offset: str
    max_limit: int
    default_limit: int | None = None


class PagesPlan(ContractModel):
    """Paging by page number: `page` counts from 1 and a missing one is the first."""

    page: str
    size: str
    max_size: int
    default_size: int | None = None


class DynamicInputPlan(ContractModel):
    """An input the caller sends to shape the read, and the root fields it may name."""

    parameter: str
    fields: list[str]


class DynamicPlan(ContractModel):
    """Request-time `sort` (`field` or `-field`), `search` and `select` (a list of fields)."""

    sort: DynamicInputPlan | None = None
    search: DynamicInputPlan | None = None
    select: DynamicInputPlan | None = None


class KeysetPlan(ContractModel):
    """Keyset paging over the read's `order`, which ends in the whole primary key and sorts empty
    values last. `after` names the cursor parameter."""

    limit: str
    after: str
    max_limit: int
    default_limit: int | None = None


class SearchOrderPlan(ContractModel):
    kind: Literal["field", "relevance"]
    field: str | None = None
    direction: Literal["asc", "desc"]


class FullTextPlan(ContractModel):
    parameter: str
    fields: list[str]
    facets: dict[str, str]
    sort: str | None
    orders: dict[str, SearchOrderPlan]


class ReadPlan(ContractModel):
    full_text: FullTextPlan | None = None
    rules: list[RulePlan] = Field(default_factory=list)
    root: str
    parameters: list[ParameterPlan]
    where: list[PredicatePlan]
    select: list[SelectionPlan]
    order: list[OrderPlan]
    many: bool
    group_by: list[ColumnPlan] = Field(default_factory=list)
    distinct: bool = False
    page: PagePlan | None = None
    keyset: KeysetPlan | None = None
    pages: PagesPlan | None = None
    # The most rows an unpaged read returns.
    most: int | None = None
    dynamic: DynamicPlan | None = None
    envelope: dict[str, str] | None = None
    missing: FailurePlan | None = None


class AssignmentPlan(ContractModel):
    field: str
    source: SourcePlan


class WritePlan(ContractModel):
    batch_input: str | None = None
    conflict_key: list[str] = Field(default_factory=list)
    conflict_updates: list[str] = Field(default_factory=list)
    on_conflict: Literal["ignore", "update"] | None = None
    on_missing: Literal["succeed"] | None = None
    root: str
    kind: str
    select: list[AssignmentPlan]
    set: list[AssignmentPlan]
    returning: list[SelectionPlan] | None = None
    envelope: str | None = None
    missing: FailurePlan | None = None
    # Rows whose marker is set are deleted: a write must not select them.
    live_marker: str | None = None


class ScopePlan(ContractModel):
    # A record matches one of the `any_of` entries and every other entry.
    any_of: bool = False
    # The relations to follow from the operation's record to the one holding `field`; a pack
    # that cannot follow them must refuse.
    through: list[PathStepPlan] = Field(default_factory=list)
    field: str
    policy: str
    name: str


class DatabaseFailurePlan(ContractModel):
    kind: str
    failure: FailurePlan
    field: str | None = None
    constraint: str | None = None


RuntimeFeature: TypeAlias = Literal["async", "retry", "idempotency", "audit", "events"]


class TransactionStepPlan(ContractModel):
    definition: TransactionStep
    operation: PersistencePlan | None = None
    input_schema: ValueSchema
    output_schema: ValueSchema
    rule: RulePlan | None = None
    failure: FailurePlan | None = None
    # How the event of an emit step is delivered.
    delivery: EventDelivery | None = None
    steps: list[TransactionStepPlan] = Field(default_factory=list)
    otherwise: list[TransactionStepPlan] = Field(default_factory=list)


class TransactionPlan(ContractModel):
    store: str
    isolation: Literal["read-committed", "repeatable-read", "serializable", "snapshot"] | None
    read_only: bool
    steps: list[TransactionStepPlan]
    result: TransactionValue
    input_schema: ValueSchema
    output_schema: ValueSchema


class CustomOperationPlan(ContractModel):
    result: str | None = None
    reads: list[str]
    writes: list[str]
    output_schema: ValueSchema


class NativeOperationPlan(ContractModel):
    namespace: str
    name: str
    kind: Literal["function", "procedure"]


class StorageHookPlan(ContractModel):
    definition: StorageHook
    operation: PersistencePlan


class EmissionPlan(ContractModel):
    """An event an operation raises when it succeeds, outside transaction steps."""

    event: str
    delivery: EventDelivery
    # A declared payload without a binding cannot be raised; the plan must refuse to run.
    has_payload: bool
    payload: ExecutionValue | None = None


class PersistencePlan(ContractModel):
    extension: Literal["provider", "query", "rank", "service"] | None = None
    idempotency: Idempotency | None = None
    hooks: list[StorageHookPlan] = Field(default_factory=list)
    native: NativeOperationPlan | None = None
    custom: CustomOperationPlan | None = None
    retry_attempts: int = 1
    retry_backoff: int = 0
    timeout_seconds: int | None = None
    atomic: TransactionPlan | None = None
    emissions: list[EmissionPlan] = Field(default_factory=list)
    store: str | None = None
    operation: str
    schemas: list[SchemaPlan]
    input: str | None = None
    input_fields: list[FieldPlan]
    read: ReadPlan | None = None
    write: WritePlan | None = None
    authenticated: bool
    # Every entry must pass; one policy of an entry is enough.
    policies: list[list[str]]
    scope: list[ScopePlan]
    checks: list[CheckPlan]
    failures: list[DatabaseFailurePlan]
    required_runtime_features: list[RuntimeFeature] = Field(default_factory=list)
    transaction: bool = False
    cache_seconds: int | None = None
    cache_shared: bool = False
    invalidates: list[str] = Field(default_factory=list)


class PersistenceSelectionContext(ContextModel):
    index: int
    parent: int | None
    name: str
    kind: Literal["field", "related", "count", "aggregate", "exists", "expression"]
    field: str | None
    source: str
    target: str
    many: bool


class PersistenceContext(ContextModel):
    document: str
    selections: list[PersistenceSelectionContext] = Field(default_factory=list)


PersistencePlan.model_rebuild()
TransactionStepPlan.model_rebuild()

StorageHookPlan.model_rebuild()
