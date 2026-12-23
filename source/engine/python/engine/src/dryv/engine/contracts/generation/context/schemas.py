from __future__ import annotations

from typing import TYPE_CHECKING, Literal, TypeAlias

from pydantic import Field, model_validator

from dryv.engine.contracts.generation.context.classification import (
    ArithmeticClassificationContext,
    ComparisonClassificationContext,
    InvariantFormClassificationContext,
    OperandClassificationContext,
    RelationClassificationContext,
    RelationLifecycleClassificationContext,
)
from dryv.engine.contracts.generation.context.common import (
    ContextModel,
    NameContext,
    NoteContext,
    OwnedSemanticContext,
    SemanticLinkContext,
)
from dryv.engine.contracts.generation.context.constraints import ArrayBoundsContext
from dryv.engine.contracts.generation.context.expression import ExpressionContext
from dryv.engine.contracts.generation.context.metadata.file import GeneratedRepresentationsContext
from dryv.engine.contracts.generation.context.partitioning import TablePartitionContext
from dryv.engine.contracts.generation.context.policy import PolicyContext
from dryv.engine.contracts.generation.context.read_plan import QueryResultContext
from dryv.engine.contracts.semantic.common import CanonicalValue
from dryv.engine.contracts.semantic.definitions.expressions import SpatialFunction
from dryv.engine.contracts.semantic.definitions.schemas import IndexMethod, SchemaRole

if TYPE_CHECKING:
    from dryv.engine.contracts.generation.context.values import (
        OperationPortLinkContext,
        SemanticValueContext,
    )

FieldMutation: TypeAlias = Literal["fixed", "system", "context", "transition"]
FieldSelect: TypeAlias = Literal["default", "optional", "never"]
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
RelationCardinality: TypeAlias = Literal["one-to-one", "one-to-many", "many-to-one", "many-to-many"]
RelationLifecycle: TypeAlias = Literal["restrict", "cascade", "detach", "reset"]
StorageKind: TypeAlias = Literal["persistent", "volatile"]
SourcePurpose: TypeAlias = Literal["value", "resolve", "options"]
ProjectionPurpose: TypeAlias = Literal["read", "create", "edit", "find", "custom"]


class DefaultValueContext(ContextModel):
    kind: Literal["value", "expression"]
    value: CanonicalValue | None
    # `value` as JSON text; null for expression defaults.
    value_json: str | None = None
    expression: SemanticLinkContext | None

    @model_validator(mode="after")
    def validate_variant(self) -> DefaultValueContext:
        if self.kind == "value" and self.expression is not None:
            raise ValueError("value defaults must not define expression")
        if self.kind == "expression" and (self.expression is None or self.value is not None):
            raise ValueError("expression defaults require expression and must not define value")
        return self


class FieldFindContext(ContextModel):
    filter: list[QueryOperator]
    sort: bool
    search: bool
    allow_nested: bool
    select: FieldSelect = "optional"


class SchemaFieldLinkContext(ContextModel):
    schema_: SemanticLinkContext = Field(validation_alias="schema", serialization_alias="schema")
    field: NameContext
    generated: GeneratedRepresentationsContext = Field(
        default_factory=lambda: GeneratedRepresentationsContext(
            all=[],
            same_pack=[],
            schema_types=None,
            schema_validation=None,
            schema_persistence=None,
            schema_examples=None,
            property_enum_types=None,
            property_types=None,
            operation_client=None,
            operation_server=None,
            operation_implementation=None,
            operation_usecase=None,
            module_provider=None,
        )
    )


class RelationContext(ContextModel):
    description: str | None = None
    is_: RelationClassificationContext = Field(
        default_factory=RelationClassificationContext,
        validation_alias="is",
        serialization_alias="is",
    )
    on_delete_is: RelationLifecycleClassificationContext = Field(
        default_factory=RelationLifecycleClassificationContext
    )
    on_update_is: RelationLifecycleClassificationContext = Field(
        default_factory=RelationLifecycleClassificationContext
    )
    enforcement: Literal["foreign-key", "reference"]
    target: SchemaFieldLinkContext
    source_fields: list[NameContext]
    target_fields: list[NameContext]
    cardinality: RelationCardinality
    on_delete: RelationLifecycle | None
    on_update: RelationLifecycle | None


class RelatedContext(ContextModel):
    via: SchemaFieldLinkContext
    inverse: SchemaFieldLinkContext | None
    cardinality: RelationCardinality | None


class FieldSourceBindingContext(ContextModel):
    target: OperationPortLinkContext
    kind: Literal["value", "field"]
    field: SchemaFieldLinkContext | None


class FieldSourceContext(ContextModel):
    name: NameContext
    purpose: SourcePurpose
    output: OperationPortLinkContext
    inputs: list[FieldSourceBindingContext]


class SchemaSourceFieldContext(ContextModel):
    name: NameContext
    source: NameContext


class SchemaSourceContext(ContextModel):
    schema_: SemanticLinkContext = Field(validation_alias="schema", serialization_alias="schema")
    purpose: ProjectionPurpose
    fields: list[SchemaSourceFieldContext]
    policies: list[SemanticLinkContext]


class FieldPolicyContext(ContextModel):
    read: PolicyContext | None
    write: PolicyContext | None


class SchemaFieldStorageContext(ContextModel):
    primary_key: bool


class GeneratedColumnContext(ContextModel):
    function: SpatialFunction
    field: NameContext
    stored: bool


class SchemaFieldContext(ContextModel):
    description: str | None = None
    name: NameContext
    renamed_from: NameContext | None = None
    # The field this one was copied from, so a form can be prefilled after a rename.
    copied_from: SchemaFieldLinkContext | None = None
    value: SemanticValueContext
    tags: list[str]
    roles: list[str]
    notes: list[NoteContext]
    optional: bool
    nullable: bool
    array: ArrayBoundsContext | None
    default: DefaultValueContext | None
    mutation: FieldMutation | None
    find: FieldFindContext | None
    sensitive: bool
    cursor: bool
    filename: bool
    mediatype: bool
    policy: FieldPolicyContext
    relation: RelationContext | None
    related: RelatedContext | None
    sources: list[FieldSourceContext]
    storage: SchemaFieldStorageContext | None
    generated: GeneratedColumnContext | None


InvariantFormKind: TypeAlias = Literal[
    "comparison", "all", "any", "any-of-all", "all-of-any", "opaque"
]
InvariantComparisonOperator: TypeAlias = Literal[
    "equal",
    "not-equal",
    "less-than",
    "less-than-or-equal",
    "greater-than",
    "greater-than-or-equal",
]
InvariantArithmeticOperator: TypeAlias = Literal["add", "subtract", "multiply", "divide"]


class InvariantTermContext(ContextModel):
    kind: Literal["field", "literal"]
    field: NameContext | None
    value: CanonicalValue | None
    value_json: str | None = None


class InvariantOperandContext(ContextModel):
    is_: OperandClassificationContext = Field(
        default_factory=OperandClassificationContext,
        validation_alias="is",
        serialization_alias="is",
    )
    operator_is: ArithmeticClassificationContext = Field(
        default_factory=ArithmeticClassificationContext
    )
    kind: Literal["field", "literal", "arithmetic"]
    field: NameContext | None
    value: CanonicalValue | None
    value_json: str | None = None
    operator: InvariantArithmeticOperator | None
    terms: list[InvariantTermContext]


class InvariantComparisonContext(ContextModel):
    is_: ComparisonClassificationContext = Field(
        default_factory=ComparisonClassificationContext,
        validation_alias="is",
        serialization_alias="is",
    )
    left: InvariantOperandContext
    operator: InvariantComparisonOperator
    right: InvariantOperandContext


class InvariantGroupContext(ContextModel):
    comparisons: list[InvariantComparisonContext]


class InvariantFormContext(ContextModel):
    """The rule in a fixed-depth shape templates can render without recursion."""

    is_: InvariantFormClassificationContext = Field(
        default_factory=InvariantFormClassificationContext,
        validation_alias="is",
        serialization_alias="is",
    )
    kind: InvariantFormKind
    comparisons: list[InvariantComparisonContext]
    groups: list[InvariantGroupContext]


class SchemaInvariantContext(ContextModel):
    description: str | None = None
    name: NameContext
    message: str | None
    # `message` as a JSON string literal.
    message_json: str | None = None
    rule: ExpressionContext
    form: InvariantFormContext


class SchemaStoragePredicateContext(ContextModel):
    rule: ExpressionContext
    form: InvariantFormContext


class SchemaStorageIndexContext(ContextModel):
    nulls_not_distinct: bool = False
    description: str | None = None
    name: str | None
    fields: list[NameContext]
    unique: bool
    method: IndexMethod
    operator_class: str | None
    text_search: str | None
    where: SchemaStoragePredicateContext | None


class SchemaStorageLookupContext(ContextModel):
    description: str | None = None
    by: list[NameContext]
    order: list[NameContext]
    seek_order: list[NameContext]


class SchemaStorageConstraintContext(ContextModel):
    description: str | None = None
    name: NameContext
    kind: Literal["no-overlap", "acyclic", "same-as", "references"]
    scope: list[NameContext]
    start: NameContext | None
    end: NameContext | None
    field: NameContext | None
    match: list[NameContext]
    fields: list[NameContext]
    target: SemanticLinkContext | None
    target_fields: list[NameContext]
    where: SchemaStoragePredicateContext | None


class SchemaStorageContext(ContextModel):
    partitioning: TablePartitionContext | None = None
    store: str | None
    name: str | None
    renamed_from: str | None = None
    namespace: str | None
    kind: StorageKind
    primary_key: list[NameContext]
    indexes: list[SchemaStorageIndexContext]
    lookups: list[SchemaStorageLookupContext]
    constraints: list[SchemaStorageConstraintContext]


class SchemaFacetsContext(ContextModel):
    storage: SchemaStorageContext | None


class StorageViewColumnContext(ContextModel):
    name: NameContext
    field: NameContext


class StorageViewPredicateContext(ContextModel):
    field: NameContext
    is_null: bool


class StorageViewContext(ContextModel):
    name: NameContext
    namespace: str
    materialized: bool
    columns: list[StorageViewColumnContext]
    where: StorageViewPredicateContext | None


ExampleOrigin: TypeAlias = Literal[
    "authored-schema", "authored-property", "enum-value", "synthesised"
]


class SchemaExampleSourceContext(ContextModel):
    """Where one part of `schema.example` came from: an authored example, an enum's first value, or a synthesis rule."""

    field: str | None
    origin: ExampleOrigin
    rule: str | None


class SchemaOwnerContext(ContextModel):
    """A field that says who a record belongs to, and the policy value that must match it."""

    field: str
    policy: SemanticLinkContext | None
    slot: str | None


class SchemaContext(OwnedSemanticContext):
    from_query: QueryResultContext | None = None
    reuse_source: bool
    # The nullable instant that marks a record deleted, with an ancestor's if inherited.
    soft_delete: str | None
    unknown_properties: Literal["reject", "strip", "keep"] | None
    owners: list[SchemaOwnerContext]
    views: list[StorageViewContext]
    role: SchemaRole | None
    abstract: bool
    extends: SchemaContext | None
    source: SchemaSourceContext | None
    fields: list[SchemaFieldContext]
    # This schema's own and projected field names in authored order; `fields` stays sorted.
    field_order: list[NameContext]
    facets: SchemaFacetsContext
    invariants: list[SchemaInvariantContext]
    examples: list[CanonicalValue]
    example: CanonicalValue | None
    example_sources: list[SchemaExampleSourceContext]
