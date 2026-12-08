"""Typed authored-state contracts produced by the Python Author SDK.

States mirror the canonical Runtime IR shapes field-for-field, except that relationships are
typed declaration references (``DeclRef`` and the port/step/context/field reference states)
instead of JSON Pointers. The matching compiler resolves those references to canonical
pointers; Runtime remains the only semantic authority.

Field metadata ``key`` names the canonical serialized key when it differs from the Python
field name (``$ref``, ``from``).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal, TypeAlias

CanonicalScalar: TypeAlias = "bool | int | float | str"
CanonicalValue: TypeAlias = (
    "bool | int | float | str | list[CanonicalValue] | dict[str, CanonicalValue] | None"
)

REF_KEY = {"key": "$ref"}

DeclarationKind: TypeAlias = Literal[
    "group",
    "primitive",
    "enum",
    "composite",
    "literal",
    "union",
    "record",
    "tuple",
    "generic",
    "temporal",
    "schema",
    "query",
    "expression",
    "policy",
    "failure",
    "event",
    "operation",
    "view",
    "workflow",
    "surface",
    "theme",
    "feature",
    "application",
]
PropertyKind: TypeAlias = Literal[
    "primitive",
    "enum",
    "composite",
    "literal",
    "union",
    "record",
    "tuple",
    "generic",
    "temporal",
]
PROPERTY_KINDS: frozenset[str] = frozenset(
    {"primitive", "enum", "composite", "literal", "union", "record", "tuple", "generic", "temporal"}
)
PortDirection: TypeAlias = Literal["input", "output"]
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
ViewRole: TypeAlias = Literal["list", "detail", "form", "dashboard", "wizard", "search"]
PolicyRole: TypeAlias = Literal[
    "authentication", "authorization", "ownership", "rate", "feature-flag"
]
EventRole: TypeAlias = Literal["domain", "integration", "notification"]
WorkflowRole: TypeAlias = Literal["saga", "process", "approval", "scheduled"]
ExplanationKind: TypeAlias = Literal[
    "info", "hint", "security", "usage", "implementation", "warning", "example"
]


StringFormat: TypeAlias = Literal[
    "uuid",
    "ulid",
    "email",
    "url",
    "uri",
    "hostname",
    "ipv4",
    "ipv6",
    "phone",
    "e164",
    "slug",
    "hex-color",
    "base64",
    "hex",
    "jwt",
    "semver",
    "mime-type",
    "locale",
    "language-tag",
    "country-code",
    "currency-code",
    "path",
    "file-path",
    "file-name",
    "regex",
    "html",
    "markdown",
    "json",
    "yaml",
    "xml",
    "csv",
]
"""The canonical string formats. Other shapes are text with a pattern."""


class DeclarationIdentity:
    """Opaque author-side identity. Canonical IR never contains it."""

    __slots__ = ("label",)

    def __init__(self, label: str) -> None:
        self.label = label

    def __repr__(self) -> str:
        return f"DeclarationIdentity({self.label!r})"


# --------------------------------------------------------------------------------------
# References
# --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DeclRef:
    kind: DeclarationKind
    identity: DeclarationIdentity = field(compare=False)
    # Identity comparison is explicit so equal-looking refs to different declarations differ.

    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, DeclRef)
            and other.kind == self.kind
            and other.identity is self.identity
        )

    def __hash__(self) -> int:
        return hash((self.kind, id(self.identity)))


@dataclass(frozen=True, slots=True)
class SchemaFieldRefState:
    schema: DeclRef
    field: str


@dataclass(frozen=True, slots=True)
class OperationPortRefState:
    operation: DeclRef
    direction: PortDirection
    index: int
    field: str | None = None


@dataclass(frozen=True, slots=True)
class WorkflowPortRefState:
    workflow: DeclRef
    direction: PortDirection
    index: int


@dataclass(frozen=True, slots=True)
class WorkflowStepRefState:
    workflow: DeclRef
    step: str


@dataclass(frozen=True, slots=True)
class ViewContextRefState:
    view: DeclRef
    context: str


# --------------------------------------------------------------------------------------
# Shared metadata and constraints
# --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SourceLocation:
    path: str
    line: int | None = None
    column: int | None = None


@dataclass(frozen=True, slots=True)
class ExplanationState:
    kind: ExplanationKind
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class LengthState:
    exact: int | None = None
    min: int | None = None
    max: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class RangeState:
    min: int | float | None = None
    max: int | float | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class PatternState:
    match: tuple[str, ...] | None = None
    starts: tuple[str, ...] | None = None
    ends: tuple[str, ...] | None = None
    allow: tuple[str, ...] | None = None
    deny: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TemporalDurationState:
    years: int | None = None
    months: int | None = None
    days: int | None = None
    hours: int | None = None
    minutes: int | None = None
    seconds: int | float | None = None
    milliseconds: int | None = None


@dataclass(frozen=True, slots=True)
class DurationState:
    seconds: int


@dataclass(frozen=True, slots=True, kw_only=True)
class DeprecationState:
    since: str
    reason: str
    replaced_by: DeclRef | None = None


# --------------------------------------------------------------------------------------
# Type expressions
# --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PrimitiveTypeState:
    name: Literal["string", "number", "boolean"]
    kind: Literal["primitive"] = "primitive"


@dataclass(frozen=True, slots=True)
class ReferenceTypeState:
    ref: DeclRef = field(metadata=REF_KEY)
    kind: Literal["reference"] = "reference"


@dataclass(frozen=True, slots=True)
class LiteralTypeState:
    value: CanonicalScalar | None
    kind: Literal["literal"] = "literal"


@dataclass(frozen=True, slots=True)
class ArrayTypeState:
    items: TypeExpressionState
    length: LengthState | None = None
    kind: Literal["array"] = "array"


@dataclass(frozen=True, slots=True)
class TupleTypeState:
    items: tuple[TypeExpressionState, ...]
    kind: Literal["tuple"] = "tuple"


@dataclass(frozen=True, slots=True)
class RecordTypeState:
    keys: TypeExpressionState
    values: TypeExpressionState
    kind: Literal["record"] = "record"


@dataclass(frozen=True, slots=True)
class ObjectTypeState:
    fields: dict[str, TypeExpressionState]
    required: tuple[str, ...]
    kind: Literal["object"] = "object"


@dataclass(frozen=True, slots=True)
class UnionTypeState:
    members: tuple[TypeExpressionState, ...]
    kind: Literal["union"] = "union"


@dataclass(frozen=True, slots=True)
class ParameterTypeState:
    name: str
    kind: Literal["parameter"] = "parameter"


@dataclass(frozen=True, slots=True)
class GenericTypeState:
    ref: DeclRef = field(metadata=REF_KEY)
    arguments: tuple[TypeExpressionState, ...] = ()
    kind: Literal["generic"] = "generic"


@dataclass(frozen=True, slots=True)
class NullableTypeState:
    value: TypeExpressionState
    kind: Literal["nullable"] = "nullable"


TypeExpressionState: TypeAlias = (
    PrimitiveTypeState
    | ReferenceTypeState
    | LiteralTypeState
    | ArrayTypeState
    | TupleTypeState
    | RecordTypeState
    | ObjectTypeState
    | UnionTypeState
    | ParameterTypeState
    | GenericTypeState
    | NullableTypeState
)


@dataclass(frozen=True, slots=True, kw_only=True)
class TypeParameterState:
    name: str
    description: str | None = None


# --------------------------------------------------------------------------------------
# Fields
# --------------------------------------------------------------------------------------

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


@dataclass(frozen=True, slots=True, kw_only=True)
class GeometryState:
    shape: GeometryShape
    srid: int
    dimensions: GeometryDimensions | None = None
    geography: Literal[True] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class FieldArrayState:
    min: int | None = None
    max: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class FieldQueryState:
    """Authored query capability; ``filter='*'`` expands to every supported operator."""

    filter: tuple[str, ...] | Literal["*"] | None = None
    sort: Literal[True] | None = None
    search: Literal[True] | None = None
    allow_nested: Literal[True] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class FieldPolicyState:
    read: DeclRef | None = None
    write: DeclRef | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ReferenceResolverState:
    application: DeclRef
    operation: DeclRef


@dataclass(frozen=True, slots=True, kw_only=True)
class StoreReferenceState:
    ref: str = field(metadata={"key": "$ref"})


@dataclass(frozen=True, slots=True, kw_only=True)
class StoreState:
    execution: ExecutionStorageState | None = None
    namespace_descriptions: dict[str, str] | None = None
    extensions: tuple[str, ...] | None = None
    description: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class StoreAccessState:
    store: StoreReferenceState
    read: bool = True
    write: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class RelationState:
    description: str | None = None
    enforcement: Literal["foreign-key", "reference"] = "foreign-key"
    resolver: ReferenceResolverState | None = None
    target: SchemaFieldRefState
    cardinality: str
    on_delete: str | None = None
    on_update: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class RelatedState:
    via: SchemaFieldRefState
    inverse: SchemaFieldRefState | None = None
    cardinality: str | None = None


@dataclass(frozen=True, slots=True)
class SourceValueInputState:
    kind: Literal["value"] = "value"


@dataclass(frozen=True, slots=True)
class SourceFieldInputState:
    value: SchemaFieldRefState
    kind: Literal["field"] = "field"


@dataclass(frozen=True, slots=True)
class FieldSourceBindingState:
    target: OperationPortRefState
    source: SourceValueInputState | SourceFieldInputState


@dataclass(frozen=True, slots=True, kw_only=True)
class FieldSourceState:
    purpose: Literal["value", "resolve", "options"]
    output: OperationPortRefState
    inputs: tuple[FieldSourceBindingState, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class CompositeFieldState:
    kind: FieldKind
    geometry: GeometryState | None = None
    ref: DeclRef | None = field(default=None, metadata=REF_KEY)
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    optional: Literal[True] | None = None
    nullable: Literal[True] | None = None
    array: FieldArrayState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class GeneratedColumnState:
    expression: DeclRef
    stored: Literal[True] = True


@dataclass(frozen=True, slots=True, kw_only=True)
class SchemaFieldState:
    description: str | None = None
    kind: FieldKind
    generated: GeneratedColumnState | None = None
    geometry: GeometryState | None = None
    ref: DeclRef | None = field(default=None, metadata=REF_KEY)
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    optional: Literal[True] | None = None
    nullable: Literal[True] | None = None
    array: FieldArrayState | None = None
    default: CanonicalValue | DeclRef = None
    mutation: Literal["create-only", "system", "context", "transition"] | None = None
    query: FieldQueryState | None = None
    sensitive: Literal[True] | None = None
    policy: FieldPolicyState | None = None
    relation: RelationState | None = None
    related: RelatedState | None = None
    sources: dict[str, FieldSourceState] | None = None


# --------------------------------------------------------------------------------------
# Properties
# --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class PropertyBaseState:
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    group: DeclRef | None = None
    feature: DeclRef | None = None
    description: str | None = None
    examples: tuple[CanonicalValue, ...] = ()
    deprecated: DeprecationState | None = None
    removed: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class StringPropertyState(PropertyBaseState):
    kind: Literal["text", "format"]
    type: Literal["string"] = "string"
    format: StringFormat | None = None
    length: LengthState | None = None
    pattern: PatternState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class NumberPropertyState(PropertyBaseState):
    kind: Literal["number", "integer", "decimal", "float", "double"]
    type: Literal["number"] = "number"
    format: str | None = None
    range: RangeState | None = None
    multiple_of: int | float | None = None
    bits: int | None = None
    unsigned: bool | None = None
    precision: int | None = None
    scale: int | None = None
    currency: str | None = None
    minor_units: Literal[True] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class BooleanPropertyState(PropertyBaseState):
    type: Literal["boolean"] = "boolean"


@dataclass(frozen=True, slots=True, kw_only=True)
class TemporalRangeState:
    min: CanonicalValue = None
    max: CanonicalValue = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TemporalPropertyState(PropertyBaseState):
    kind: str
    precision: Literal["second", "millisecond", "microsecond"] | None = None
    point: DeclRef | None = None
    range: TemporalRangeState | None = None
    past: Literal[True] | TemporalDurationState | None = None
    future: Literal[True] | TemporalDurationState | None = None
    time_zone: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class EnumMemberState:
    value: CanonicalScalar
    title: str | None = None
    description: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class EnumPropertyState(PropertyBaseState):
    values: dict[str, EnumMemberState]
    ordered: Literal[True] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class CompositePropertyState(PropertyBaseState):
    fields: dict[str, CompositeFieldState]
    invariants: tuple[DeclRef, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class LiteralPropertyState(PropertyBaseState):
    value: CanonicalScalar | None


@dataclass(frozen=True, slots=True, kw_only=True)
class UnionPropertyState(PropertyBaseState):
    discriminant: str
    members: dict[str, TypeExpressionState]


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordPropertyState(PropertyBaseState):
    keys: TypeExpressionState
    values: TypeExpressionState


@dataclass(frozen=True, slots=True, kw_only=True)
class TuplePropertyState(PropertyBaseState):
    items: tuple[TypeExpressionState, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class GenericDefinitionState(PropertyBaseState):
    parameters: tuple[TypeParameterState, ...]
    value: TypeExpressionState
    kind: Literal["definition"] = "definition"


@dataclass(frozen=True, slots=True, kw_only=True)
class GenericApplicationState(PropertyBaseState):
    ref: DeclRef = field(metadata=REF_KEY)
    arguments: tuple[TypeExpressionState, ...]
    kind: Literal["application"] = "application"


PropertyState: TypeAlias = (
    StringPropertyState
    | NumberPropertyState
    | BooleanPropertyState
    | TemporalPropertyState
    | EnumPropertyState
    | CompositePropertyState
    | LiteralPropertyState
    | UnionPropertyState
    | RecordPropertyState
    | TuplePropertyState
    | GenericDefinitionState
    | GenericApplicationState
)


# --------------------------------------------------------------------------------------
# Schemas
# --------------------------------------------------------------------------------------


IndexMethod = Literal["btree", "gist", "gin", "brin", "hash"]


@dataclass(frozen=True, slots=True, kw_only=True)
class StorageIndexState:
    nulls_not_distinct: Literal[True] | None = None
    description: str | None = None
    fields: tuple[str, ...]
    unique: Literal[True] | None = None
    name: str | None = None
    where: DeclRef | None = None
    method: IndexMethod | None = None
    operator_class: str | None = None
    text_search: str | None = None


PartitionScalarState: TypeAlias = str | int | float | bool | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ListPartitionBoundState:
    kind: Literal["list"] = "list"
    values: tuple[PartitionScalarState, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class RangePartitionBoundState:
    kind: Literal["range"] = "range"
    lower: tuple[PartitionScalarState, ...] | None = None
    upper: tuple[PartitionScalarState, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class HashPartitionBoundState:
    kind: Literal["hash"] = "hash"
    modulus: int
    remainder: int


@dataclass(frozen=True, slots=True, kw_only=True)
class DefaultPartitionBoundState:
    kind: Literal["default"] = "default"


PartitionBoundState: TypeAlias = (
    ListPartitionBoundState
    | RangePartitionBoundState
    | HashPartitionBoundState
    | DefaultPartitionBoundState
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RangePartitionSeriesState:
    start: str
    end: str
    unit: Literal["day", "month", "year"]
    name: str
    step: int = 1


@dataclass(frozen=True, slots=True, kw_only=True)
class StoragePartitionState:
    name: str
    bound: PartitionBoundState
    partitioning: StoragePartitioningState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class StoragePartitioningState:
    strategy: Literal["list", "range", "hash"]
    keys: tuple[str, ...]
    partitions: tuple[StoragePartitionState, ...]
    series: RangePartitionSeriesState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class StorageConstraintState:
    name: str
    kind: Literal["references", "same-as", "acyclic", "no-overlap"]
    description: str | None = None
    fields: tuple[str, ...] = ()
    target: DeclRef | None = None
    target_fields: tuple[str, ...] = ()
    field: str | None = None
    match: tuple[str, ...] = ()
    scope: tuple[str, ...] = ()
    start: str | None = None
    end: str | None = None
    where: DeclRef | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ChangeBindingState:
    source: Literal["current", "previous", "change-id"]
    path: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class StorageHookState:
    name: str
    event: Literal["insert", "update", "delete"]
    timing: Literal["before", "after", "after-commit"]
    coverage: Literal["managed-writes", "all-writes"]
    operation: DeclRef
    inputs: Mapping[str, ChangeBindingState]


@dataclass(frozen=True, slots=True, kw_only=True)
class StorageState:
    hooks: tuple[StorageHookState, ...] = ()
    constraints: tuple[StorageConstraintState, ...] | None = None
    partitioning: StoragePartitioningState | None = None
    store: StoreReferenceState | None = None
    name: str | None = None
    namespace: str | None = None
    kind: Literal["persistent", "volatile"] = "persistent"
    primary_key: tuple[str, ...] | None = None
    indexes: tuple[StorageIndexState, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SchemaFacetsState:
    storage: StorageState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ProjectionUsageState:
    optional: bool | None = None
    nullable: bool | None = None
    array: Literal[False] | FieldArrayState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ProjectionSelectionState:
    """Authored projection selection; the compiler resolves it into canonical fields."""

    source: DeclRef
    purpose: Literal["read", "create", "edit", "query", "custom"]
    policies: tuple[DeclRef, ...] | None = None
    pick: tuple[str, ...] | None = None
    omit: tuple[str, ...] | None = None
    rename: dict[str, str] = field(default_factory=dict)
    usage: dict[str, ProjectionUsageState] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class QueryRelationState:
    field: SchemaFieldRefState
    direction: Literal["forward", "reverse"]


@dataclass(frozen=True, slots=True)
class QueryColumnState:
    path: tuple[QueryRelationState, ...]
    field: SchemaFieldRefState


QueryOperator: TypeAlias = Literal[
    "equal", "less-than", "less-than-or-equal", "greater-than", "greater-than-or-equal", "prefix"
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


QueryPredicateState: TypeAlias = QueryComparisonState | QueryNullState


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
class QueryExpressionSelectionState:
    rule: DeclRef
    value: DeclRef
    kind: Literal["expression"] = "expression"


QuerySelectionState: TypeAlias = (
    QueryExpressionSelectionState
    | QueryFieldSelectionState
    | QueryRelatedSelectionState
    | QueryCountSelectionState
)


@dataclass(frozen=True, slots=True)
class QueryParameterState:
    value: DeclRef
    optional: bool = False


@dataclass(frozen=True, slots=True)
class QueryPageState:
    limit: str
    offset: str
    max_limit: int


@dataclass(frozen=True, slots=True)
class QueryKeysetState:
    limit: str
    after: tuple[str, ...]
    max_limit: int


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


@dataclass(frozen=True, slots=True)
class QueryResultSourceState:
    query: DeclRef
    selection_path: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class StorageViewState:
    lifecycle: Literal["migrations", "objects"] = "migrations"
    query: DeclRef
    namespace: str | None = None
    materialized: Literal[True] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SchemaState:
    views: dict[str, StorageViewState] | None = None
    role: str | None = None
    fields: dict[str, SchemaFieldState]
    group: DeclRef | None = None
    feature: DeclRef | None = None
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    description: str | None = None
    abstract: Literal[True] | None = None
    extends: DeclRef | None = None
    projection: ProjectionSelectionState | None = None
    from_query: QueryResultSourceState | None = None
    facets: SchemaFacetsState | None = None
    invariants: tuple[SchemaInvariantState, ...] | None = None
    examples: tuple[CanonicalValue, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SchemaInvariantState:
    description: str | None = None
    name: str
    rule: DeclRef
    message: str | None = None


# --------------------------------------------------------------------------------------
# Expressions
# --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LiteralExpressionState:
    value: CanonicalValue


@dataclass(frozen=True, slots=True)
class ContextExpressionState:
    context: str
    path: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True)
class DurationExpressionState:
    duration: TemporalDurationState


@dataclass(frozen=True, slots=True)
class ComparisonExpressionState:
    operator: str
    left: ExpressionNodeState
    right: ExpressionNodeState


@dataclass(frozen=True, slots=True)
class ArithmeticExpressionState:
    operator: str
    values: tuple[ExpressionNodeState, ...]


@dataclass(frozen=True, slots=True)
class LogicalExpressionState:
    operator: str
    values: tuple[ExpressionNodeState, ...]


@dataclass(frozen=True, slots=True)
class UnaryExpressionState:
    operator: str
    value: ExpressionNodeState


@dataclass(frozen=True, slots=True)
class NowExpressionState:
    function: Literal["now"] = "now"


@dataclass(frozen=True, slots=True)
class InTimeZoneExpressionState:
    value: ExpressionNodeState
    time_zone: str
    function: Literal["in-time-zone"] = "in-time-zone"


@dataclass(frozen=True, slots=True)
class ConvertExpressionState:
    function: Literal["date", "time", "date-time", "instant", "year-month"]
    value: ExpressionNodeState


SpatialFunction: TypeAlias = Literal["envelope", "centroid", "area"]


@dataclass(frozen=True, slots=True)
class SpatialExpressionState:
    function: SpatialFunction
    field: str


ExpressionNodeState: TypeAlias = (
    SpatialExpressionState
    | LiteralExpressionState
    | ContextExpressionState
    | DurationExpressionState
    | ComparisonExpressionState
    | ArithmeticExpressionState
    | LogicalExpressionState
    | UnaryExpressionState
    | NowExpressionState
    | InTimeZoneExpressionState
    | ConvertExpressionState
    | DeclRef
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ExpressionState:
    value: ExpressionNodeState
    group: DeclRef | None = None
    feature: DeclRef | None = None
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    description: str | None = None


# --------------------------------------------------------------------------------------
# Behavior
# --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicyContextState:
    requires: dict[str, DeclRef] | None = None
    provides: dict[str, DeclRef] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicyState:
    role: str | None = None
    group: DeclRef | None = None
    feature: DeclRef | None = None
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    description: str | None = None
    context: PolicyContextState | None = None
    rule: DeclRef | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class FailureState:
    code: str
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    group: DeclRef | None = None
    feature: DeclRef | None = None
    description: str | None = None
    payload: TypeExpressionState | None = None


@dataclass(frozen=True, slots=True)
class OperationListenerState:
    operation: DeclRef
    kind: Literal["operation"] = "operation"


@dataclass(frozen=True, slots=True)
class WorkflowListenerState:
    workflow: DeclRef
    kind: Literal["workflow"] = "workflow"


@dataclass(frozen=True, slots=True, kw_only=True)
class EventState:
    role: str | None = None
    group: DeclRef | None = None
    feature: DeclRef | None = None
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    description: str | None = None
    payload: DeclRef | None = None
    listeners: tuple[OperationListenerState | WorkflowListenerState, ...] = ()


@dataclass(frozen=True, slots=True)
class ValuePortState:
    value: DeclRef
    name: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class AccessState:
    authenticated: bool = False
    policies: tuple[DeclRef, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicyProvidedValueState:
    policy: DeclRef
    name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class OperationScopeBindingState:
    target: SchemaFieldRefState
    source: PolicyProvidedValueState


@dataclass(frozen=True, slots=True, kw_only=True)
class OperationScopeState:
    bindings: tuple[OperationScopeBindingState, ...]


@dataclass(frozen=True, slots=True)
class RateLimitState:
    limit: int
    window: DurationState


@dataclass(frozen=True, slots=True)
class CacheState:
    ttl: DurationState


@dataclass(frozen=True, slots=True)
class RequiredState:
    required: bool = True


@dataclass(frozen=True, slots=True, kw_only=True)
class RetryState:
    max_attempts: int
    backoff: DurationState | None = None


@dataclass(frozen=True, slots=True)
class IdempotencyState:
    key: OperationPortRefState


@dataclass(frozen=True, slots=True, kw_only=True)
class ExecutionState:
    mode: Literal["sync", "async"] = "sync"
    timeout: DurationState | None = None
    rate_limit: RateLimitState | None = None
    cache: CacheState | None = None
    transaction: RequiredState | None = None
    retry: RetryState | None = None
    idempotency: IdempotencyState | None = None
    audit: RequiredState | None = None
    invalidates: tuple[DeclRef, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class RepresentationState:
    kind: str
    media_type: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class HttpInputState:
    kind: Literal["path", "query", "query-object", "header", "cookie", "body", "multipart", "form"]
    name: str | None = None
    representation: RepresentationState | None = None


@dataclass(frozen=True, slots=True)
class HttpInputBindingState:
    port: OperationPortRefState
    source: HttpInputState


@dataclass(frozen=True, slots=True)
class HttpResponseHeaderState:
    name: str
    value: str | None = None
    field: str | None = None


@dataclass(frozen=True, slots=True)
class HttpOutputState:
    status: int
    representations: tuple[RepresentationState, ...]
    headers: tuple[HttpResponseHeaderState, ...] = ()


@dataclass(frozen=True, slots=True)
class HttpOutputBindingState:
    port: OperationPortRefState
    response: HttpOutputState


@dataclass(frozen=True, slots=True, kw_only=True)
class HttpFailureState:
    failure: DeclRef
    status: int
    representation: RepresentationState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class HttpFacetState:
    method: str
    path: str
    description: str | None = None
    inputs: tuple[HttpInputBindingState, ...] = ()
    outputs: tuple[HttpOutputBindingState, ...] = ()
    failures: tuple[HttpFailureState, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class WebSocketFacetState:
    path: str
    description: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class RpcFacetState:
    method: str | None = None
    description: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class DailyScheduleState:
    hour: int
    minute: int = 0
    time_zone: str = "UTC"
    kind: Literal["daily"] = "daily"


@dataclass(frozen=True, slots=True)
class IntervalScheduleState:
    every: DurationState
    kind: Literal["interval"] = "interval"


@dataclass(frozen=True, slots=True, kw_only=True)
class ScheduleFacetState:
    schedule: DailyScheduleState | IntervalScheduleState
    description: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class OperationFacetsState:
    """Operation reachability, at most one facet per kind (decision 0012)."""

    http: HttpFacetState | None = None
    websocket: WebSocketFacetState | None = None
    rpc: RpcFacetState | None = None
    schedule: ScheduleFacetState | None = None


@dataclass(frozen=True, slots=True)
class QueryInputBindingState:
    port: OperationPortRefState
    kind: Literal["input"] = "input"


@dataclass(frozen=True, slots=True)
class QueryPolicyBindingState:
    source: PolicyProvidedValueState
    kind: Literal["policy"] = "policy"


QueryEnvelopeMember: TypeAlias = Literal["rows", "total", "limit", "offset"]


@dataclass(frozen=True, slots=True)
class OperationQueryState:
    query: DeclRef
    parameters: dict[str, QueryInputBindingState | QueryPolicyBindingState]
    envelope: dict[str, QueryEnvelopeMember] | None = None
    missing: DeclRef | None = None


AssignmentKind: TypeAlias = Literal[
    "input", "policy", "literal", "uuid", "now", "default", "increment"
]
DatabaseFailureKind: TypeAlias = Literal[
    "not-null", "foreign-key", "referenced", "unique", "check", "exclusion"
]


@dataclass(frozen=True, slots=True)
class AssignmentState:
    kind: AssignmentKind
    port: OperationPortRefState | None = None
    policy: DeclRef | None = None
    name: str | None = None
    value: CanonicalValue = None
    by: int | None = None


@dataclass(frozen=True, slots=True)
class MutationFieldState:
    field: SchemaFieldRefState
    value: AssignmentState


@dataclass(frozen=True, slots=True)
class MutationState:
    kind: Literal["create", "update", "delete", "soft-delete"]
    target: DeclRef
    select: tuple[MutationFieldState, ...] = ()
    assignments: tuple[MutationFieldState, ...] = field(default=(), metadata={"key": "set"})
    returning: DeclRef | None = None
    envelope: str | None = None
    missing: DeclRef | None = None


@dataclass(frozen=True, slots=True)
class OperationCheckState:
    rule: DeclRef
    failure: DeclRef


@dataclass(frozen=True, slots=True)
class DatabaseFailureState:
    kind: DatabaseFailureKind
    failure: DeclRef
    field: SchemaFieldRefState | None = None
    constraint: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class OperationEffectsState:
    reads: tuple[StoreReferenceState, ...] = ()
    writes: tuple[StoreReferenceState, ...] = ()
    external: bool = False
    transaction: Literal["participant", "forbidden"] = "forbidden"


@dataclass(frozen=True, slots=True, kw_only=True)
class OperationState:
    effects: OperationEffectsState | None = None
    group: DeclRef | None = None
    feature: DeclRef | None = None
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    description: str | None = None
    role: str | None = None
    inputs: tuple[ValuePortState, ...] = ()
    outputs: tuple[ValuePortState, ...] = ()
    failures: tuple[DeclRef, ...] = ()
    emissions: tuple[EventEmissionState, ...] | None = None
    emits: tuple[DeclRef, ...] = ()
    access: AccessState = AccessState()
    scope: OperationScopeState | None = None
    query: OperationQueryState | None = None
    mutation: MutationState | None = None
    checks: tuple[OperationCheckState, ...] | None = None
    database_failures: tuple[DatabaseFailureState, ...] | None = None
    output_array: Literal[True] | None = None
    execution: ExecutionState = ExecutionState()
    facets: OperationFacetsState = OperationFacetsState()


# --------------------------------------------------------------------------------------
# Interaction
# --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class SurfaceState:
    kind: Literal["web", "mobile", "desktop", "cli", "embedded"]
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    group: DeclRef | None = None
    description: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class PresentSourceState:
    port: OperationPortRefState
    select: tuple[tuple[str, ...], ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class PresentPartState:
    source: PresentSourceState
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    description: str | None = None
    collection: Literal["list", "table"] | None = None
    context: tuple[OperationInputBindingState, ...] | None = None
    kind: Literal["present"] = "present"


@dataclass(frozen=True, slots=True)
class CollectContextBindingState:
    path: tuple[str, ...]
    source: ViewContextRefState


@dataclass(frozen=True, slots=True, kw_only=True)
class CollectTargetState:
    port: OperationPortRefState
    collect: tuple[tuple[str, ...], ...] | None = None
    context: tuple[CollectContextBindingState, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class CollectPartState:
    target: CollectTargetState
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    description: str | None = None
    flow: Literal["inline", "overlay", "destination"] | None = None
    kind: Literal["collect"] = "collect"


@dataclass(frozen=True, slots=True)
class OperationInputBindingState:
    target: OperationPortRefState
    source: ViewContextRefState


@dataclass(frozen=True, slots=True, kw_only=True)
class InvokePartState:
    operation: DeclRef
    context: tuple[OperationInputBindingState, ...] | None = None
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    description: str | None = None
    emphasis: Literal["normal", "primary", "danger"] | None = None
    kind: Literal["invoke"] = "invoke"


PartState: TypeAlias = PresentPartState | CollectPartState | InvokePartState


@dataclass(frozen=True, slots=True)
class ViewPresentationState:
    surface: DeclRef
    layout: Literal["flow", "master-detail"] | None = None
    peers: tuple[DeclRef, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ViewState:
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    role: str | None = None
    group: DeclRef | None = None
    feature: DeclRef | None = None
    description: str | None = None
    context: dict[str, DeclRef] = field(default_factory=dict)
    parts: dict[str, PartState] = field(default_factory=dict)
    presentations: dict[str, ViewPresentationState] = field(default_factory=dict)


# --------------------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class WorkflowInputSourceState:
    port: WorkflowPortRefState
    kind: Literal["workflow-input"] = "workflow-input"
    path: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True)
class StepOutputSourceState:
    step: WorkflowStepRefState
    index: int
    kind: Literal["step-output"] = "step-output"
    path: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True)
class EventPayloadSourceState:
    step: WorkflowStepRefState
    kind: Literal["event-payload"] = "event-payload"
    path: tuple[str, ...] | None = None


WorkflowValueSourceState: TypeAlias = (
    WorkflowInputSourceState | StepOutputSourceState | EventPayloadSourceState
)


@dataclass(frozen=True, slots=True)
class StepInputBindingState:
    target: int
    source: WorkflowValueSourceState


@dataclass(frozen=True, slots=True)
class WorkflowOutputBindingState:
    target: WorkflowPortRefState
    source: WorkflowValueSourceState


@dataclass(frozen=True, slots=True)
class StepCompensationState:
    operation: DeclRef
    inputs: tuple[StepInputBindingState, ...] = ()


@dataclass(frozen=True, slots=True)
class OperationStepState:
    compensation: StepCompensationState | None = field(default=None, kw_only=True)
    operation: DeclRef
    inputs: tuple[StepInputBindingState, ...] = ()
    kind: Literal["operation"] = "operation"


@dataclass(frozen=True, slots=True)
class NestedWorkflowStepState:
    compensation: StepCompensationState | None = field(default=None, kw_only=True)
    workflow: DeclRef
    inputs: tuple[StepInputBindingState, ...] = ()
    kind: Literal["workflow"] = "workflow"


@dataclass(frozen=True, slots=True, kw_only=True)
class WaitStepState:
    correlation: tuple[WaitCorrelationState, ...] | None = None
    event: DeclRef
    timeout: DurationState | None = None
    kind: Literal["wait"] = "wait"


StepState: TypeAlias = (
    "OperationStepState | NestedWorkflowStepState | WaitStepState | ForkStepState | JoinStepState"
)


@dataclass(frozen=True, slots=True, kw_only=True)
class TransitionState:
    from_: WorkflowStepRefState = field(metadata={"key": "from"})
    to: WorkflowStepRefState
    when: DeclRef | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class WorkflowState:
    on_failure: Literal["park", "compensate"] | None = field(default=None, kw_only=True)
    on_cancel: Literal["cancel", "compensate"] | None = field(default=None, kw_only=True)
    on_race_loss: Literal["retain", "compensate"] | None = field(default=None, kw_only=True)
    role: str | None = None
    start: WorkflowStepRefState
    steps: dict[str, StepState]
    group: DeclRef | None = None
    feature: DeclRef | None = None
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    description: str | None = None
    inputs: tuple[ValuePortState, ...] = ()
    outputs: tuple[ValuePortState, ...] = ()
    output_bindings: tuple[WorkflowOutputBindingState, ...] = ()
    transitions: tuple[TransitionState, ...] = ()


# --------------------------------------------------------------------------------------
# Composition
# --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class HttpScopeState:
    root: str


@dataclass(frozen=True, slots=True, kw_only=True)
class StorageScopeState:
    namespace: str | None = None
    store: StoreReferenceState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ScopeFacetsState:
    http: HttpScopeState | None = None
    storage: StorageScopeState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class GroupState:
    parent: DeclRef | None = None
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    description: str | None = None
    policies: tuple[DeclRef, ...] = ()
    facets: ScopeFacetsState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class FeatureState:
    group: DeclRef
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    description: str | None = None


@dataclass(frozen=True, slots=True)
class ThemeTokenAliasState:
    token: str


@dataclass(frozen=True, slots=True)
class ThemeDimensionState:
    value: float
    unit: Literal["px", "rem"]


@dataclass(frozen=True, slots=True, kw_only=True)
class ThemeShadowState:
    color: str
    offset_x: ThemeDimensionState
    offset_y: ThemeDimensionState
    blur: ThemeDimensionState
    spread: ThemeDimensionState


ThemeTokenValueState: TypeAlias = (
    str
    | float
    | int
    | tuple[str, ...]
    | tuple[float, float, float, float]
    | ThemeDimensionState
    | ThemeShadowState
    | ThemeTokenAliasState
)


@dataclass(frozen=True, slots=True)
class ThemeTokenState:
    kind: Literal[
        "color",
        "dimension",
        "font-family",
        "font-weight",
        "duration",
        "cubic-bezier",
        "number",
        "shadow",
    ]
    value: ThemeTokenValueState


@dataclass(frozen=True, slots=True)
class ThemeRoleRefState:
    token: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ThemeModeState:
    roles: dict[str, ThemeRoleRefState]
    color_scheme: Literal["light", "dark"] | None = None
    contrast: Literal["standard", "more"] | None = None
    density: Literal["comfortable", "compact"] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ThemeState:
    group: DeclRef | None = None
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    description: str | None = None
    tokens: dict[str, ThemeTokenState]
    roles: dict[str, ThemeRoleRefState]
    modes: dict[str, ThemeModeState] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ApplicationDestinationState:
    view: DeclRef
    presentation: str | None = None


@dataclass(frozen=True, slots=True)
class ApplicationTransitionState:
    from_: str = field(metadata={"key": "from"})
    to: str
    operation: DeclRef | None = None
    kind: Literal["replace", "overlay"] = "replace"


@dataclass(frozen=True, slots=True, kw_only=True)
class ConsumedOperationState:
    application: DeclRef
    operation: DeclRef


@dataclass(frozen=True, slots=True, kw_only=True)
class ApplicationState:
    execution: ApplicationExecutionState | None = None
    stores: tuple[StoreAccessState, ...] = ()
    provides: tuple[DeclRef, ...] = ()
    consumes: tuple[ConsumedOperationState, ...] = ()
    group: DeclRef | None = None
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    description: str | None = None
    groups: tuple[DeclRef, ...] = ()
    policies: tuple[DeclRef, ...] = ()
    facets: ScopeFacetsState | None = None
    surfaces: tuple[DeclRef, ...] = ()
    theme: DeclRef | None = None
    destinations: dict[str, ApplicationDestinationState] = field(default_factory=dict)
    transitions: dict[str, ApplicationTransitionState] = field(default_factory=dict)


@dataclass(frozen=True, slots=True, kw_only=True)
class TransactionValueState:
    kind: Literal["input", "step", "policy", "literal", "object"]
    path: tuple[str, ...] = ()
    step: str | None = None
    policy: DeclRef | None = None
    name: str | None = None
    value: CanonicalValue = None
    fields: dict[str, TransactionValueState] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TransactionStepState:
    name: str
    kind: Literal["call", "evaluate", "require", "branch", "savepoint"]
    input: TransactionValueState
    operation: DeclRef | None = None
    rule: DeclRef | None = None
    failure: DeclRef | None = None
    output: DeclRef | None = None
    steps: tuple[TransactionStepState, ...] = ()
    otherwise: tuple[TransactionStepState, ...] = ()
    recover: tuple[DeclRef, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class TransactionQueryState:
    kind: Literal["transaction"] = "transaction"
    group: DeclRef | None
    feature: DeclRef | None
    store: StoreReferenceState
    isolation: Literal["read-committed", "repeatable-read", "serializable", "snapshot"] | None
    read_only: bool
    input: DeclRef
    output: DeclRef
    steps: tuple[TransactionStepState, ...]
    result: TransactionValueState


DeclarationState: TypeAlias = (
    PropertyState
    | SchemaState
    | QueryState
    | TransactionQueryState
    | ExpressionState
    | PolicyState
    | FailureState
    | EventState
    | OperationState
    | ViewState
    | WorkflowState
    | SurfaceState
    | ThemeState
    | FeatureState
    | ApplicationState
)

RegistryName: TypeAlias = Literal[
    "primitives",
    "enums",
    "composites",
    "literals",
    "unions",
    "records",
    "tuples",
    "generics",
    "temporal",
    "schemas",
    "queries",
    "expressions",
    "policies",
    "failures",
    "events",
    "operations",
    "views",
    "workflows",
    "surfaces",
    "themes",
    "features",
    "applications",
]


@dataclass(frozen=True, slots=True)
class RegisteredDeclaration:
    """One declaration registered in a group registry under a group-local name."""

    registry: RegistryName
    group: str
    name: str
    identity: DeclarationIdentity
    kind: DeclarationKind
    state: DeclarationState
    origin: SourceLocation | None = None


@dataclass(frozen=True, slots=True)
class RegisteredGroup:
    name: str
    identity: DeclarationIdentity
    state: GroupState
    origin: SourceLocation | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class InfoState:
    title: str
    version: str
    description: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class RegisteredApplication:
    name: str
    identity: DeclarationIdentity
    state: ApplicationState
    origin: SourceLocation | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthorState:
    """Complete authored snapshot of one Dryv app."""

    representation_version: str
    author_version: str
    key: str
    info: InfoState
    stores: dict[str, StoreState]
    root_applications: tuple[RegisteredApplication, ...]
    groups: tuple[RegisteredGroup, ...]
    declarations: tuple[RegisteredDeclaration, ...]
    info_origin: SourceLocation | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ExecutionStorageState:
    namespace: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ApplicationExecutionState:
    store: StoreReferenceState
    workflows: tuple[DeclRef, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class ExecutionValueState:
    kind: Literal["input", "output", "policy", "literal", "object"]
    path: tuple[str, ...] | None = None
    policy: DeclRef | None = None
    name: str | None = None
    value: CanonicalValue = None
    fields: dict[str, ExecutionValueState] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class EventEmissionState:
    event: DeclRef
    payload: ExecutionValueState


@dataclass(frozen=True, slots=True)
class WaitCorrelationState:
    event_path: tuple[str, ...]
    source: WorkflowValueSourceState


@dataclass(frozen=True, slots=True)
class ForkStepState:
    join: WorkflowStepRefState
    kind: Literal["fork"] = "fork"


@dataclass(frozen=True, slots=True)
class JoinBindingState:
    branch: WorkflowStepRefState
    target: int
    source: WorkflowValueSourceState


@dataclass(frozen=True, slots=True)
class JoinStepState:
    fork: WorkflowStepRefState
    mode: Literal["all", "first-success"]
    outputs: tuple[ValuePortState, ...] = ()
    bindings: tuple[JoinBindingState, ...] = ()
    kind: Literal["join"] = "join"
