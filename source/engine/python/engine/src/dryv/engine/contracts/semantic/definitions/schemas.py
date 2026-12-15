"""How a field may change. Absent means editable. create-only: set once on creation. system: set by
the system. context: set from the request context (signed-in user, app). transition: changed only
by state transitions."""

from __future__ import annotations

from typing import Literal, TypeAlias

from pydantic import Field, field_validator, model_validator

from dryv.engine.contracts.semantic.foundation.common import (
    CanonicalValue,
    ContractModel,
    SemanticMetadata,
)
from dryv.engine.contracts.semantic.foundation.refs import (
    FailureRef,
    ApplicationRef,
    ExpressionRef,
    FeatureRef,
    GroupRef,
    OperationRef,
    PolicyRef,
    QueryRef,
    SchemaFieldRef,
    SchemaRef,
    StoreRef,
)

from .field_sources import FieldSource as FieldSource
from .field_sources import FieldSourceBinding as FieldSourceBinding
from .field_sources import FieldSourceInput as FieldSourceInput
from .field_sources import SourceFieldInput as SourceFieldInput
from .field_sources import SourcePurpose as SourcePurpose
from .field_sources import SourceValueInput as SourceValueInput
from .hooks import StorageHook
from .partitioning import PostgresPartitioning
from .queries import QueryResultSource
from .schema_invariants import SchemaInvariant as SchemaInvariant
from .schema_storage import (
    IndexMethod as IndexMethod,
)
from .schema_storage import (
    SchemaStorageConstraint as SchemaStorageConstraint,
)
from .schema_storage import (
    SchemaStorageIndex as SchemaStorageIndex,
)
from .schema_storage import check_renames

FieldKind: TypeAlias = Literal["property", "schema", "unknown", "dynamic", "geometry"]
GeometryShape: TypeAlias = Literal[
    "any",
    "point",
    "linestring",
    "polygon",
    "multipoint",
    "multilinestring",
    "multipolygon",
    "geometrycollection",
]
GeometryDimensions: TypeAlias = Literal["xy", "xyz", "xym", "xyzm"]


class Geometry(ContractModel):
    shape: GeometryShape
    srid: int = Field(ge=0, le=998999)
    dimensions: GeometryDimensions | None = None
    geography: Literal[True] | None = None
    """Store as a geography (distances and areas on the ellipsoid) instead of a planar geometry."""

    @field_validator("dimensions")
    @classmethod
    def omit_default_dimensions(cls, value: GeometryDimensions | None) -> GeometryDimensions | None:
        return None if value == "xy" else value


FieldMutation: TypeAlias = Literal["create-only", "system", "context", "transition"]
FieldSelect: TypeAlias = Literal["default", "optional", "never"]
RelationCardinality: TypeAlias = Literal["one-to-one", "one-to-many", "many-to-one", "many-to-many"]
RelationLifecycle: TypeAlias = Literal["restrict", "cascade", "detach", "reset"]
ProjectionPurpose: TypeAlias = Literal["read", "create", "edit", "query", "custom"]
StorageKind: TypeAlias = Literal["persistent", "volatile"]
QueryOperator: TypeAlias = Literal[
    "equal",
    "not-equal",
    "in",
    "not-in",
    "contains",
    "starts-with",
    "ends-with",
    "greater-than",
    "greater-than-or-equal",
    "less-than",
    "less-than-or-equal",
    "between",
    "before",
    "after",
    "is-null",
    "is-not-null",
    "exists",
    "not-exists",
    "contains-any",
    "contains-all",
    "is-empty",
    "is-not-empty",
]

_PROPERTY_PREFIXES = (
    "#/properties/primitives/",
    "#/properties/enums/",
    "#/properties/composites/",
    "#/properties/literals/",
    "#/properties/unions/",
    "#/properties/records/",
    "#/properties/tuples/",
    "#/properties/generics/",
    "#/properties/temporal/",
)


class FieldArray(ContractModel):
    """Canonical array usage; an empty object means an unbounded array."""

    min: int | None = Field(default=None, ge=0)
    max: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_bounds(self) -> FieldArray:
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("array min must not exceed max")
        return self


class FieldReference(SemanticMetadata):
    kind: FieldKind
    geometry: Geometry | None = None
    ref: str | None = Field(
        default=None, validation_alias="$ref", serialization_alias="$ref", min_length=3
    )

    @model_validator(mode="after")
    def validate_target(self) -> FieldReference:
        if (self.kind == "geometry") != (self.geometry is not None):
            raise ValueError("geometry fields require geometry specifications exclusively")
        if self.kind == "property":
            if self.ref is None or not self.ref.startswith(_PROPERTY_PREFIXES):
                raise ValueError("property fields must reference #/properties/")
        elif self.kind == "schema":
            if self.ref is None or not self.ref.startswith("#/schemas/"):
                raise ValueError("schema fields must reference #/schemas/")
        elif self.ref is not None:
            raise ValueError(f"{self.kind} fields must not define $ref")
        return self


class FieldShape(FieldReference):
    optional: Literal[True] | None = None
    nullable: Literal[True] | None = None
    array: FieldArray | None = None


class CompositeField(FieldShape):
    pass


class FieldPolicy(ContractModel):
    read: PolicyRef | None = None
    write: PolicyRef | None = None

    @model_validator(mode="after")
    def validate_shape(self) -> FieldPolicy:
        if self.read is None and self.write is None:
            raise ValueError("field policy requires read or write")
        return self


class FieldQuery(ContractModel):
    filter: list[QueryOperator] | None = None
    sort: Literal[True] | None = None
    search: Literal[True] | None = None
    allow_nested: Literal[True] | None = None
    select: FieldSelect | None = None
    """default: selected unless narrowed. optional (absent): selectable on request. never: never selectable."""

    @field_validator("filter")
    @classmethod
    def validate_filter(cls, value: list[QueryOperator] | None) -> list[QueryOperator] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("query filter must be omitted when empty")
        if len(set(value)) != len(value):
            raise ValueError("query filter operators must be unique")
        return sorted(value)

    @model_validator(mode="after")
    def validate_shape(self) -> FieldQuery:
        if all(
            value is None
            for value in (self.filter, self.sort, self.search, self.allow_nested, self.select)
        ):
            raise ValueError("query requires at least one enabled capability")
        return self


class ReferenceResolver(ContractModel):
    application: ApplicationRef
    operation: OperationRef


class Relation(ContractModel):
    description: str | None = None
    target: SchemaFieldRef
    enforcement: Literal["foreign-key", "reference"] = "foreign-key"
    resolver: ReferenceResolver | None = None
    cardinality: RelationCardinality
    on_delete: RelationLifecycle | None = None
    on_update: RelationLifecycle | None = None


class Related(ContractModel):
    via: SchemaFieldRef
    inverse: SchemaFieldRef | None = None
    cardinality: RelationCardinality | None = None


class ProjectionField(ContractModel):
    """Resolved projection mapping for one effective output field."""

    source_field: str = Field(validation_alias="from", serialization_alias="from", min_length=1)
    optional: bool | None = None
    nullable: bool | None = None
    array: FieldArray | Literal[False] | None = None


class Projection(ContractModel):
    source: SchemaRef
    purpose: ProjectionPurpose
    policies: list[PolicyRef] | None = None
    fields: dict[str, ProjectionField] = Field(min_length=1)

    @field_validator("policies")
    @classmethod
    def normalize_policies(cls, value: list[PolicyRef] | None) -> list[PolicyRef] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("projection policies must be omitted when empty")
        unique = {item.ref: item for item in value}
        return [unique[ref] for ref in sorted(unique)]


class SchemaStorage(ContractModel):
    hooks: list[StorageHook] = Field(default_factory=list)
    """Storage facet. Abstract Schemas may contribute rules without identity."""

    name: str | None = Field(default=None, min_length=1)
    renamed_from: str | None = Field(default=None, min_length=1)
    """The table name this storage had before, so that its rows move to the current name."""
    store: StoreRef | None = None
    namespace: str | None = Field(default=None, pattern=r"^[A-Za-z][A-Za-z0-9_]*$")
    """Logical storage namespace, such as a database schema. Defaults from the owning group."""
    partitioning: PostgresPartitioning | None = None
    kind: StorageKind = "persistent"
    primary_key: list[str] | None = Field(default=None, min_length=1)
    indexes: list[SchemaStorageIndex] | None = None
    constraints: list[SchemaStorageConstraint] | None = None

    @model_validator(mode="after")
    def validate_rename(self) -> SchemaStorage:
        if self.renamed_from is not None and self.renamed_from == self.name:
            raise ValueError("storage renamed_from must differ from name")
        return self

    @field_validator("constraints")
    @classmethod
    def validate_constraints(
        cls, value: list[SchemaStorageConstraint] | None
    ) -> list[SchemaStorageConstraint] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("storage constraints must be omitted when empty")
        names = [item.name for item in value]
        if len(set(names)) != len(names):
            raise ValueError("schema storage constraint names must be unique")
        return value

    @field_validator("primary_key")
    @classmethod
    def validate_primary_key(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        if any(not field for field in value):
            raise ValueError("primary key fields must not be empty")
        if len(set(value)) != len(value):
            raise ValueError("primary key fields must be unique")
        return value

    @field_validator("indexes")
    @classmethod
    def validate_indexes(
        cls, value: list[SchemaStorageIndex] | None
    ) -> list[SchemaStorageIndex] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("storage indexes must be omitted when empty")
        names = [index.name for index in value if index.name is not None]
        if len(set(names)) != len(names):
            raise ValueError("schema storage index names must be unique")
        signatures = [index.signature() for index in value]
        if len(set(signatures)) != len(signatures):
            raise ValueError("schema storage indexes must be unique")
        return value


class SchemaFacets(ContractModel):
    storage: SchemaStorage | None = None

    @model_validator(mode="after")
    def validate_shape(self) -> SchemaFacets:
        if self.storage is None:
            raise ValueError("facets requires at least one semantic facet")
        return self


class DeferredRelation(ContractModel):
    """A relation to a target that is not authored or composed yet.

    ``target`` is ``<schema registry name>.<field>``. The field is a plain typed value with no foreign key;
    once the target schema exists in the composed IR, validation fails until a real ``relation`` replaces this.
    """

    target: str = Field(pattern=r"^[A-Za-z0-9_.]+\.[A-Za-z0-9_]+$")
    reason: str = Field(min_length=1)


class GeneratedColumn(ContractModel):
    expression: ExpressionRef
    stored: Literal[True] = True


class SchemaField(FieldShape):
    description: str | None = None
    renamed_from: str | None = Field(default=None, min_length=1)
    """The name this field had before, so that storage keeps its data under the new name."""
    copied_from: SchemaFieldRef | None = None
    """The field this one was copied from. Lineage only: it adds no relation or storage meaning."""
    generated: GeneratedColumn | None = None
    default: ExpressionRef | CanonicalValue | None = None
    mutation: FieldMutation | None = None
    query: FieldQuery | None = None
    sensitive: Literal[True] | None = None
    policy: FieldPolicy | None = None
    relation: Relation | None = None
    deferred_relation: DeferredRelation | None = None
    related: Related | None = None
    sources: dict[str, FieldSource] | None = None

    @field_validator("default", mode="before")
    @classmethod
    def validate_default(cls, value: object) -> ExpressionRef | CanonicalValue:
        if isinstance(value, (ExpressionRef, CanonicalValue)):
            return value
        if (
            isinstance(value, dict)
            and isinstance(value.get("$ref"), str)
            and value["$ref"].startswith("#/expressions/")
        ):
            return ExpressionRef.model_validate(value)
        return CanonicalValue.model_validate(value)

    @field_validator("sources")
    @classmethod
    def validate_sources(
        cls, value: dict[str, FieldSource] | None
    ) -> dict[str, FieldSource] | None:
        if value is not None and not value:
            raise ValueError("field sources must be omitted when empty")
        return value

    @model_validator(mode="after")
    def validate_semantic_extensions(self) -> SchemaField:
        if self.generated is not None and (
            self.default is not None
            or self.array is not None
            or self.relation is not None
            or self.related is not None
        ):
            raise ValueError("generated columns cannot declare a default, array or relation")
        if self.relation is not None and self.related is not None:
            raise ValueError("a field cannot define both relation and related")
        if self.relation is not None and self.kind != "property":
            raise ValueError("relation requires a property field")
        if self.related is not None and self.kind != "schema":
            raise ValueError("related requires a schema field")
        return self


SchemaRole: TypeAlias = Literal[
    "entity",
    "value",
    "request",
    "response",
    "command",
    "query",
    "filter",
    "event",
    "view-model",
    "config",
]


class StorageView(ContractModel):
    lifecycle: Literal["migrations", "objects"] = "migrations"
    query: QueryRef
    namespace: str | None = Field(default=None, pattern=r"^[A-Za-z][A-Za-z0-9_]*$")
    materialized: Literal[True] | None = None


class SchemaOwner(ContractModel):
    """The field saying who a record belongs to, and the policy value that must match it."""

    field: str = Field(min_length=1)
    # Absent when `field` is a relation to an owned schema, which says whose the record is.
    policy: PolicyRef | None = None
    name: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def validate_source(self) -> SchemaOwner:
        if (self.policy is None) != (self.name is None):
            raise ValueError("an owner policy and value name are declared together")
        return self


class SchemaUnique(ContractModel):
    """No two records share these fields, among those the condition covers."""

    fields: list[str] = Field(min_length=1)
    when: ExpressionRef | None = None
    failure: FailureRef


class Schema(SemanticMetadata):
    group: GroupRef
    role: SchemaRole | None = None
    feature: FeatureRef | None = None
    description: str | None = None
    abstract: Literal[True] | None = None
    extends: SchemaRef | None = None
    projection: Projection | None = None
    from_query: QueryResultSource | None = None
    views: dict[str, StorageView] | None = None
    fields: dict[str, SchemaField] = Field(default_factory=dict)
    # Authored reading order of `fields` and `projection.fields`; inherited fields come first.
    field_order: list[str] | None = None
    # Who a record belongs to. Every operation on it is limited to the caller's records.
    # Two entries mean exactly one of the two fields is set on each record.
    owner: list[SchemaOwner] | None = Field(default=None, min_length=1, max_length=2)
    facets: SchemaFacets | None = None
    # Replaces the operation's choice wherever this schema is the input.
    unknown_properties: Literal["reject", "strip", "keep"] | None = None
    invariants: list[SchemaInvariant] | None = None
    unique: list[SchemaUnique] | None = Field(default=None, min_length=1)
    # The nullable instant that marks a record deleted. Inherited; reads and unique rules skip
    # marked records unless a read asks for them.
    soft_delete: str | None = Field(default=None, min_length=1)
    examples: list[CanonicalValue] | None = None

    @model_validator(mode="after")
    def validate_renames(self) -> Schema:
        check_renames({name: field.renamed_from for name, field in self.fields.items()})
        return self

    @model_validator(mode="after")
    def validate_field_order(self) -> Schema:
        declared = [*(self.projection.fields if self.projection else ()), *self.fields]
        if self.field_order is not None and sorted(self.field_order) != sorted(declared):
            raise ValueError("field_order must list each declared and projected field once")
        return self

    @model_validator(mode="after")
    def validate_query_shape(self) -> Schema:
        if self.from_query is not None and (
            self.fields or self.extends or self.projection or self.abstract or self.facets
        ):
            raise ValueError(
                "query-derived schemas cannot declare fields, inheritance, projection or storage"
            )
        return self

    @field_validator("invariants")
    @classmethod
    def validate_invariants(
        cls, value: list[SchemaInvariant] | None
    ) -> list[SchemaInvariant] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("schema invariants must be omitted when empty")
        names = [item.name for item in value]
        if len(set(names)) != len(names):
            raise ValueError("schema invariant names must be unique")
        return value

    @field_validator("examples")
    @classmethod
    def validate_examples(cls, value: list[CanonicalValue] | None) -> list[CanonicalValue] | None:
        if value is not None and not value:
            raise ValueError("schema examples must be omitted when empty")
        return value
