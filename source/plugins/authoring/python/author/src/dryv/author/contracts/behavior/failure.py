"""Typed authored behavior failure contracts."""

from __future__ import annotations

from dataclasses import dataclass

from dryv.author.contracts.foundation.common import DeclRef, ExplanationState
from dryv.author.contracts.foundation.types import TypeExpressionState


@dataclass(frozen=True, slots=True, kw_only=True)
class FailureState:
    code: str
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    group: DeclRef | None = None
    feature: DeclRef | None = None
    description: str | None = None
    payload: TypeExpressionState | None = None
