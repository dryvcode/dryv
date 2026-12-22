"""Typed authored composition application contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from dryv.author.contracts.composition.scopes import ScopeFacetsState
from dryv.author.contracts.foundation.common import (
    CanonicalValue,
    DeclRef,
    DurationState,
    NoteState,
)
from dryv.author.contracts.persistence.stores import StoreAccessState, StoreReferenceState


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
class ApplicationRelayState:
    application: DeclRef
    operation: DeclRef
    policies: tuple[DeclRef, ...]
    approvals: Literal["exact"] | None = None
    expiry: DurationState | None = None
    streams: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class ApplicationState:
    execution: ApplicationExecutionState | None = None
    stores: tuple[StoreAccessState, ...] = ()
    provides: tuple[DeclRef, ...] = ()
    consumes: tuple[ConsumedOperationState, ...] = ()
    relays: tuple[ApplicationRelayState, ...] | None = None
    group: DeclRef | None = None
    tags: tuple[str, ...] | None = None
    roles: tuple[str, ...] | None = None
    notes: tuple[NoteState, ...] | None = None
    description: str | None = None
    groups: tuple[DeclRef, ...] = ()
    policies: tuple[DeclRef, ...] = ()
    facets: ScopeFacetsState | None = None
    surfaces: tuple[DeclRef, ...] = ()
    theme: DeclRef | None = None
    destinations: dict[str, ApplicationDestinationState] = field(default_factory=dict)
    transitions: dict[str, ApplicationTransitionState] = field(default_factory=dict)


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
