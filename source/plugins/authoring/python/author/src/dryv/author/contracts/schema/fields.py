"""Typed authored schema fields contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, TypeAlias

from dryv.author.contracts.foundation.common import (
    REF_KEY,
    CanonicalValue,
    DeclRef,
    NoteState,
    OperationPortRefState,
    SchemaFieldRefState,
)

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
class FieldFindState:
    """Authored find capability; ``filter='*'`` expands to every supported operator."""

    filter: tuple[str, ...] | Literal["*"] | None = None
    sort: Literal[True] | None = None
    search: Literal[True] | None = None
    allow_nested: Literal[True] | None = None
    select: Literal["default", "optional", "never"] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class FieldPolicyState:
    read: DeclRef | None = None
    write: DeclRef | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ReferenceResolverState:
    application: DeclRef
    operation: DeclRef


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
class DeferredRelationState:
    target: str
    reason: str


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
    notes: tuple[NoteState, ...] | None = None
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
    renamed_from: str | None = None
    copied_from: SchemaFieldRefState | None = None
    kind: FieldKind
    generated: GeneratedColumnState | None = None
    geometry: GeometryState | None = None
    ref: DeclRef | None = field(default=None, metadata=REF_KEY)
    tags: tuple[str, ...] | None = None
    roles: tuple[str, ...] | None = None
    notes: tuple[NoteState, ...] | None = None
    optional: Literal[True] | None = None
    nullable: Literal[True] | None = None
    array: FieldArrayState | None = None
    default: CanonicalValue | DeclRef = None
    default_present: bool = field(default=False, metadata={"internal": True})
    mutation: Literal["fixed", "system", "context", "transition"] | None = None
    find: FieldFindState | None = None
    sensitive: Literal[True] | None = None
    cursor: Literal[True] | None = None
    filename: Literal[True] | None = None
    mediatype: Literal[True] | None = None
    policy: FieldPolicyState | None = None
    relation: RelationState | None = None
    related: RelatedState | None = None
    deferred_relation: DeferredRelationState | None = None
    sources: dict[str, FieldSourceState] | None = None
