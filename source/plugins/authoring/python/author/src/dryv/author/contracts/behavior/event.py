"""Typed authored behavior event contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from dryv.author.contracts.composition.application import ExecutionValueState
from dryv.author.contracts.foundation.common import DeclRef, NoteState

if TYPE_CHECKING:
    from dryv.author.contracts.behavior.operation import OperationScopeState, PolicyEitherState

EventDelivery = Literal["at-least-once", "at-most-once"]


@dataclass(frozen=True, slots=True)
class OperationListenerState:
    operation: DeclRef
    kind: Literal["operation"] = "operation"


@dataclass(frozen=True, slots=True)
class WorkflowListenerState:
    workflow: DeclRef
    kind: Literal["workflow"] = "workflow"


@dataclass(frozen=True, slots=True, kw_only=True)
class LiveDeliveryState:
    path: str
    policies: tuple[DeclRef | PolicyEitherState, ...]
    scope: OperationScopeState | None = None
    across: Literal[True] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class EventState:
    role: str | None = None
    group: DeclRef | None = None
    feature: DeclRef | None = None
    tags: tuple[str, ...] | None = None
    roles: tuple[str, ...] | None = None
    notes: tuple[NoteState, ...] | None = None
    description: str | None = None
    payload: DeclRef | None = None
    delivery: EventDelivery | None = None
    live: LiveDeliveryState | None = None
    listeners: tuple[OperationListenerState | WorkflowListenerState, ...] = ()


@dataclass(frozen=True, slots=True)
class EventEmissionState:
    event: DeclRef
    payload: ExecutionValueState
