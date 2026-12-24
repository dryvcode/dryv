from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, TypeAlias

from pydantic import BaseModel

from dryv.engine.contracts.generation.packs import (
    FilterClassifier,
    SelectionScope,
    SelectionSubject,
)

ContextCardinality: TypeAlias = Literal["one", "optional", "collection", "named-map"]
CollectionOrdering: TypeAlias = Literal["none", "semantic", "canonical", "planner", "declared"]
ContextSourceClass: TypeAlias = Literal[
    "runtime-ir",
    "planning",
    "pack-configuration",
    "derived",
    "mixed",
]
CompositionKind: TypeAlias = Literal["local", "borrowed", "reference"]
ReferenceBoundary: TypeAlias = Literal["none", "bounded-link", "full-context"]
ContextProviderId: TypeAlias = Literal[
    "semantic",
    "naming",
    "ownership",
    "application",
    "planning-file",
    "pack-input",
    "derived",
]
CollectorKind: TypeAlias = Literal["group", "feature", "scope"]
RootAvailability: TypeAlias = Literal[
    "rendered-file",
    "all-invocations",
    "global-demand",
    "collects-scope",
    "collects-group",
    "collects-feature",
]
ContextTypeKind: TypeAlias = Literal["object", "named-map", "recursive-root", "variant-root"]
NamedMapKeyPolicy: TypeAlias = Literal[
    "pack-input-declaration",
    "planned-symbol-declaration",
]


@dataclass(frozen=True, slots=True)
class ContextTypeRef:
    key: str


@dataclass(frozen=True, slots=True)
class ContextRootPath:
    segments: tuple[str, ...]

    @property
    def dotted(self) -> str:
        return ".".join(self.segments)


@dataclass(frozen=True, slots=True)
class ContextFieldPolicy:
    field: str
    ordering: CollectionOrdering | None = None
    source: ContextSourceClass | None = None
    provider: ContextProviderId | None = None
    composition: CompositionKind | None = None
    reference_boundary: ReferenceBoundary | None = None
    targets: tuple[ContextTypeRef, ...] | None = None


@dataclass(frozen=True, slots=True)
class ContextTypeRegistration:
    model: type[BaseModel]
    key: str
    kind: ContextTypeKind = "object"
    source: ContextSourceClass = "runtime-ir"
    provider: ContextProviderId = "semantic"
    named_map_key_policy: NamedMapKeyPolicy | None = None
    variants: tuple[ContextTypeRef, ...] = ()


@dataclass(frozen=True, slots=True)
class ContextFieldDefinition:
    name: str
    cardinality: ContextCardinality
    required: bool
    ordering: CollectionOrdering
    source: ContextSourceClass
    composition: CompositionKind
    reference_boundary: ReferenceBoundary
    targets: tuple[ContextTypeRef, ...]
    provider: ContextProviderId


@dataclass(frozen=True, slots=True)
class ContextTypeDefinition:
    key: str
    model: type[BaseModel]
    kind: ContextTypeKind
    fields: tuple[ContextFieldDefinition, ...]
    source: ContextSourceClass
    provider: ContextProviderId
    named_map_key_policy: NamedMapKeyPolicy | None = None
    variants: tuple[ContextTypeRef, ...] = ()


@dataclass(frozen=True, slots=True)
class SubjectContextDefinition:
    subject: SelectionSubject
    singular_root: ContextRootPath
    plural_root: ContextRootPath
    allowed_scopes: tuple[SelectionScope, ...]
    collectors: tuple[CollectorKind, ...]
    filter_classifiers: tuple[FilterClassifier, ...]
    context_type: ContextTypeRef


@dataclass(frozen=True, slots=True)
class MetadataRootDefinition:
    root: ContextRootPath
    context_type: ContextTypeRef
    availability: tuple[RootAvailability, ...]
