"""Typed authored schema schema contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from dryv.author.contracts.foundation.common import CanonicalValue, DeclRef, NoteState
from dryv.author.contracts.persistence.read import QueryResultSourceState
from dryv.author.contracts.persistence.storage import StorageViewState
from dryv.author.contracts.schema.fields import SchemaFieldState
from dryv.author.contracts.schema.projection import ProjectionSelectionState, SchemaFacetsState


@dataclass(frozen=True, slots=True, kw_only=True)
class SchemaState:
    views: dict[str, StorageViewState] | None = None
    role: str | None = None
    fields: dict[str, SchemaFieldState]
    group: DeclRef | None = None
    feature: DeclRef | None = None
    tags: tuple[str, ...] | None = None
    roles: tuple[str, ...] | None = None
    notes: tuple[NoteState, ...] | None = None
    description: str | None = None
    abstract: Literal[True] | None = None
    extends: DeclRef | None = None
    projection: ProjectionSelectionState | None = None
    from_query: QueryResultSourceState | None = None
    facets: SchemaFacetsState | None = None
    owner: tuple[SchemaOwnerState, ...] | None = None
    invariants: tuple[SchemaInvariantState, ...] | None = None
    examples: tuple[CanonicalValue, ...] | None = None
    unique: tuple[SchemaUniqueState, ...] | None = None
    soft_delete: str | None = None
    unknown_properties: Literal["reject", "strip", "keep"] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SchemaUniqueState:
    fields: tuple[str, ...]
    when: DeclRef | None = None
    failure: DeclRef


@dataclass(frozen=True, slots=True, kw_only=True)
class SchemaOwnerState:
    field: str
    policy: DeclRef | None = None
    name: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SchemaInvariantState:
    description: str | None = None
    name: str
    rule: DeclRef
    message: str | None = None
