"""Typed schema evolution plans; independent of execution and workspace I/O."""

from __future__ import annotations

from typing import Literal

from pydantic import (
    Field,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

from dryv.engine.contracts.generation.packs import DryvPack
from dryv.engine.contracts.generation.templates import TemplateResource
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.expressions import SpatialExpression
from dryv.engine.contracts.semantic.definitions.partitioning import (
    PostgresPartition,
    PostgresPartitioning,
)
from dryv.engine.contracts.semantic.definitions.schemas import Geometry, IndexMethod
from dryv.engine.contracts.semantic.foundation.common import ContractModel

from .checks import CheckSnapshot

Scalar = str | int | float | bool | None


class ColumnSnapshot(ContractModel):
    name: str
    type: Literal[
        "text",
        "text[]",
        "uuid",
        "integer",
        "bigint",
        "numeric",
        "double precision",
        "boolean",
        "date",
        "timestamp",
        "timestamptz",
        "jsonb",
        "geometry",
    ]
    nullable: bool = False
    has_default: bool = False
    default: Scalar = None
    geometry: Geometry | None = None
    generated: SpatialExpression | None = None

    @model_serializer(mode="wrap")
    def omit_optional_fields(self, handler: SerializerFunctionWrapHandler) -> object:
        value = handler(self)
        if self.geometry is None:
            value.pop("geometry", None)
        if self.generated is None:
            value.pop("generated", None)
        return value


class NullPredicateSnapshot(ContractModel):
    field: str
    is_null: bool


class IndexTermSnapshot(ContractModel):
    field: str
    is_null: bool | None = None
    boolean: bool | None = None
    negated: bool = False

    @model_validator(mode="after")
    def check_operand(self) -> IndexTermSnapshot:
        if (self.is_null is None) == (self.boolean is None) or (
            self.negated and self.boolean is None
        ):
            raise ValueError("A partial index term needs one null test or boolean comparison")
        return self


class IndexPredicateSnapshot(IndexTermSnapshot):
    additional: list[IndexTermSnapshot] = Field(default_factory=list)

    def identity(self) -> str:
        if self.is_null is not None and not self.additional:
            return f"{self.field}:{self.is_null}"
        return self.model_dump_json(exclude_none=True)


class IndexSnapshot(ContractModel):
    full_text: bool = False
    nulls_not_distinct: bool = False
    name: str
    columns: list[str]
    unique: bool = False
    method: IndexMethod | None = None
    where: IndexPredicateSnapshot | None = None

    @model_validator(mode="after")
    def validate_null_equality(self) -> IndexSnapshot:
        if self.nulls_not_distinct and not self.unique:
            raise ValueError("nulls_not_distinct requires a unique index")
        return self

    @model_serializer(mode="wrap")
    def omit_optional_fields(self, handler: SerializerFunctionWrapHandler) -> object:
        value = handler(self)
        if not self.full_text:
            value.pop("full_text", None)
        if not self.nulls_not_distinct:
            value.pop("nulls_not_distinct", None)
        if self.method is None:
            value.pop("method", None)
        if self.where is None:
            value.pop("where", None)
        return value


class ForeignKeySnapshot(ContractModel):
    name: str
    columns: list[str]
    target_namespace: str
    target_table: str
    target_columns: list[str]
    on_delete: str | None = None
    on_update: str | None = None


class TableSnapshot(ContractModel):
    schema_ref: str
    namespace: str
    name: str
    columns: list[ColumnSnapshot]
    primary_key: list[str] = Field(default_factory=list)
    indexes: list[IndexSnapshot] = Field(default_factory=list)
    foreign_keys: list[ForeignKeySnapshot] = Field(default_factory=list)
    checks: list[CheckSnapshot] = Field(default_factory=list)
    partitioning: PostgresPartitioning | None = None

    @model_serializer(mode="wrap")
    def omit_partitioning(self, handler: SerializerFunctionWrapHandler) -> object:
        value = handler(self)
        if not self.checks:
            value.pop("checks", None)
        if self.partitioning is None:
            value.pop("partitioning", None)
        return value


class ViewColumnSnapshot(ContractModel):
    name: str
    field: str


class ViewSnapshot(ContractModel):
    name: str
    namespace: str
    source_namespace: str
    source_table: str
    materialized: bool
    columns: list[ViewColumnSnapshot]
    where: NullPredicateSnapshot | None = None


class StorageComment(ContractModel):
    """One explicitly managed PostgreSQL object description; null clears it."""

    kind: Literal["namespace", "table", "column", "constraint", "index"]
    namespace: str = Field(min_length=1)
    table: str | None = None
    name: str | None = None
    description: str | None = None

    @field_validator("description")
    @classmethod
    def normalize_empty_description(cls, value: str | None) -> str | None:
        # PostgreSQL treats the empty string as comment removal.
        return value or None

    @model_validator(mode="after")
    def validate_target(self) -> StorageComment:
        if (self.kind not in {"namespace", "index"}) != (self.table is not None):
            raise ValueError("table is required exclusively for table/column/constraint comments")
        if (self.kind in {"column", "constraint", "index"}) != (self.name is not None):
            raise ValueError("name is required exclusively for column/constraint comments")
        if any(
            value is not None and (not value or "\x00" in value)
            for value in (self.namespace, self.table, self.name)
        ):
            raise ValueError("comment identifiers must be nonempty and cannot contain NUL")
        if self.description is not None and "\x00" in self.description:
            raise ValueError("PostgreSQL descriptions cannot contain NUL")
        return self


class StorageSnapshot(ContractModel):
    version: Literal["dryv.storage-snapshot/v1alpha1"] = "dryv.storage-snapshot/v1alpha1"
    store: str
    tables: list[TableSnapshot] = Field(default_factory=list)
    unsupported: list[str] = Field(default_factory=list)
    comments: list[StorageComment] = Field(default_factory=list)
    views: list[ViewSnapshot] = Field(default_factory=list)
    extensions: list[str] = Field(default_factory=list)

    @model_serializer(mode="wrap")
    def omit_optional_fields(self, handler: SerializerFunctionWrapHandler) -> object:
        value = handler(self)
        if not self.comments:
            value.pop("comments", None)
        if not self.views:
            value.pop("views", None)
        if not self.extensions:
            value.pop("extensions", None)
        return value


class ObservedTable(ContractModel):
    namespace: str
    name: str
    columns: list[ColumnSnapshot]
    primary_key: list[str] = Field(default_factory=list)
    indexes: list[IndexSnapshot] = Field(default_factory=list)
    foreign_keys: list[ForeignKeySnapshot] = Field(default_factory=list)
    checks: list[CheckSnapshot] = Field(default_factory=list)
    has_rows: bool = False
    partition_rows: dict[str, bool] = Field(default_factory=dict)
    partitioning: PostgresPartitioning | None = None

    @model_serializer(mode="wrap")
    def omit_partitioning(self, handler: SerializerFunctionWrapHandler) -> object:
        value = handler(self)
        if not self.partition_rows:
            value.pop("partition_rows", None)
        if not self.checks:
            value.pop("checks", None)
        if self.partitioning is None:
            value.pop("partitioning", None)
        return value


class DatabaseObservation(ContractModel):
    comments: list[StorageComment] = Field(default_factory=list)
    database: str
    tables: list[ObservedTable] = Field(default_factory=list)
    views: list[ViewSnapshot] = Field(default_factory=list)
    extensions: list[str] = Field(default_factory=list)


ChangeKind = Literal[
    "add-check",
    "drop-check",
    "set-comment",
    "create-partition",
    "change-partitioning",
    "create-table",
    "add-column",
    "create-index",
    "create-view",
    "drop-view",
    "create-extension",
    "add-foreign-key",
    "rename-table",
    "rename-column",
    "alter-column",
    "drop-column",
    "drop-table",
    "drop-index",
    "drop-foreign-key",
    "change-primary-key",
    "manual",
]


class MigrationChange(ContractModel):
    previous_name: str | None = None
    check: CheckSnapshot | None = None
    comment: StorageComment | None = None
    id: str
    kind: ChangeKind
    namespace: str
    table: str
    column: ColumnSnapshot | None = None
    definition: TableSnapshot | None = None
    index: IndexSnapshot | None = None
    foreign_key: ForeignKeySnapshot | None = None
    intervention_required: bool = False
    reason: str | None = None
    view: ViewSnapshot | None = None
    extension: str | None = None
    partition: PostgresPartition | None = None
    partition_depth: int = 0

    @model_serializer(mode="wrap")
    def omit_optional_fields(self, handler: SerializerFunctionWrapHandler) -> object:
        value = handler(self)
        if self.previous_name is None:
            value.pop("previous_name", None)
        if self.check is None:
            value.pop("check", None)
        if self.comment is None:
            value.pop("comment", None)
        if self.view is None:
            value.pop("view", None)
        if self.extension is None:
            value.pop("extension", None)
        if self.partition is None:
            value.pop("partition", None)
        if not self.partition_depth:
            value.pop("partition_depth", None)
        return value


class MigrationIntervention(ContractModel):
    change_id: str
    instructions: str = Field(min_length=1)
    sql: str | None = Field(default=None, min_length=1)
    verify_sql: str | None = Field(default=None, min_length=1)
    generated_drop_check: bool = False

    @model_validator(mode="after")
    def validate_sql(self) -> MigrationIntervention:
        if self.generated_drop_check:
            if self.sql is not None or self.verify_sql is not None or not self.transactional:
                raise ValueError("generated check replacement must use the transactional renderer")
        elif not self.sql or not self.verify_sql:
            raise ValueError("manual intervention requires SQL and verification")
        return self

    destructive: bool = False
    transactional: bool = True


class MigrationPlanRequest(ContractModel):
    store: str
    before: StorageSnapshot
    target: DryvIR
    observation: DatabaseObservation
    interventions: list[MigrationIntervention] = Field(default_factory=list)


class MigrationPlan(ContractModel):
    version: Literal["dryv.migration-plan/v1alpha1"] = "dryv.migration-plan/v1alpha1"
    id: str
    store: str
    database: str
    before: StorageSnapshot
    after: StorageSnapshot
    changes: list[MigrationChange]
    interventions: list[MigrationIntervention] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    ready: bool


class MigrationRenderRequest(ContractModel):
    plan: MigrationPlan
    pack: DryvPack
    resources: tuple[TemplateResource, ...]


class MigrationRenderedStep(ContractModel):
    id: str
    sql: str
    verify_sql: str | None = None
    transactional: bool = True
    destructive: bool = False


class MigrationRenderedRelease(ContractModel):
    plan: MigrationPlan
    pack_digest: str
    steps: list[MigrationRenderedStep]


class RuntimeIRText(ContractModel):
    content: str
    format: Literal["json", "yaml", "jsonl"]


class MigrationPlanningInput(ContractModel):
    store: str
    before: StorageSnapshot
    target: RuntimeIRText
    observation: DatabaseObservation
    interventions: list[MigrationIntervention] = Field(default_factory=list)


class MigrationRenderingInput(ContractModel):
    plan: MigrationPlan
    pack_content: str
    pack_format: Literal["json", "yaml"] = "yaml"
    resources: tuple[TemplateResource, ...]


class MigrationVerificationInput(ContractModel):
    expected: StorageSnapshot
    observation: DatabaseObservation


class MigrationVerification(ContractModel):
    matches: bool
    issues: list[str]
