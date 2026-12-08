"""Typed authored interaction view contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, TypeAlias

from dryv.author.contracts.foundation.common import (
    DeclRef,
    ExplanationState,
    OperationPortRefState,
    ViewContextRefState,
)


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
