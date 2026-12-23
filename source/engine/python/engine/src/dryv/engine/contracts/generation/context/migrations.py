from __future__ import annotations

from typing import Literal

from pydantic import Field

from dryv.engine.contracts.generation.context.common import ContextModel
from dryv.engine.contracts.generation.migrations.checks import CheckOperator
from dryv.engine.contracts.semantic.definitions.schemas import IndexMethod

from .partitioning import PartitionContext


class MigrationPredicateContext(ContextModel):
    field: str
    is_null: bool


class MigrationIndexTermContext(ContextModel):
    field: str
    is_null: bool | None
    boolean: bool | None
    negated: bool


class MigrationColumnContext(ContextModel):
    name: str
    type: str
    nullable: bool
    has_default: bool
    value_kind: str
    value_text: str
    generated_function: str | None
    generated_field: str | None


class MigrationViewColumnContext(ContextModel):
    name: str
    field: str


class MigrationViewContext(ContextModel):
    source_namespace: str
    source_table: str
    materialized: bool
    columns: list[MigrationViewColumnContext]
    where: MigrationPredicateContext | None


class MigrationCommentContext(ContextModel):
    kind: str
    namespace: str
    table: str | None
    name: str | None
    description: str | None


class MigrationCheckLiteralContext(ContextModel):
    kind: Literal["null", "string", "number", "boolean"]
    text: str


class MigrationCheckTokenContext(ContextModel):
    kind: Literal[
        "field",
        "literal",
        "operator",
        "group-open",
        "group-close",
        "predicate-open",
        "predicate-close",
        "character-count",
        "element-count",
        "enum-array",
    ]
    field: str | None = None
    members: list[str] = Field(default_factory=list)
    operator: CheckOperator | None = None
    literal: MigrationCheckLiteralContext | None = None


class MigrationCheckContext(ContextModel):
    name: str
    tokens: list[MigrationCheckTokenContext]


class MigrationChangeContext(ContextModel):
    previous_name: str | None = None
    check: MigrationCheckContext | None = None
    comment: MigrationCommentContext | None
    id: str
    kind: str
    namespace: str
    table: str
    columns: list[MigrationColumnContext]
    primary_key: list[str]
    index_name: str | None
    index_columns: list[str]
    index_full_text: bool = False
    index_nulls_not_distinct: bool = False
    index_unique: bool
    index_method: IndexMethod
    index_where: list[MigrationIndexTermContext]
    view: MigrationViewContext | None
    extension: str | None
    foreign_key_name: str | None
    foreign_key_columns: list[str]
    target_namespace: str | None
    target_table: str | None
    target_columns: list[str]
    on_delete: str | None
    on_update: str | None
    manual_sql: str | None
    verify_sql: str | None
    transactional: bool
    destructive: bool
    partition_strategy: str | None
    partition_keys: list[str]
    partition: PartitionContext | None


class MigrationContext(ContextModel):
    id: str
    store: str
    changes: list[MigrationChangeContext]
