"""Typed authored composition scopes contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from dryv.author.contracts.foundation.common import DeclRef, NoteState
from dryv.author.contracts.persistence.stores import StoreReferenceState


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
    extends: DeclRef | None = None
    abstract: Literal[True] | None = None
    tags: tuple[str, ...] | None = None
    roles: tuple[str, ...] | None = None
    notes: tuple[NoteState, ...] | None = None
    description: str | None = None
    policies: tuple[DeclRef, ...] = ()
    facets: ScopeFacetsState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class FeatureState:
    module_scope: str | None = None
    group: DeclRef
    extends: DeclRef | None = None
    abstract: Literal[True] | None = None
    tags: tuple[str, ...] | None = None
    roles: tuple[str, ...] | None = None
    notes: tuple[NoteState, ...] | None = None
    description: str | None = None
