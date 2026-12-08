"""Typed authored composition scopes contracts."""

from __future__ import annotations

from dataclasses import dataclass

from dryv.author.contracts.foundation.common import DeclRef, ExplanationState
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
