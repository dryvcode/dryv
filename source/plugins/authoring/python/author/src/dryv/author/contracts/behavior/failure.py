"""Typed authored behavior failure contracts."""

from __future__ import annotations

from dataclasses import dataclass

from dryv.author.contracts.foundation.common import DeclRef, NoteState
from dryv.author.contracts.foundation.types import TypeExpressionState


@dataclass(frozen=True, slots=True, kw_only=True)
class FailureState:
    code: str
    tags: tuple[str, ...] | None = None
    roles: tuple[str, ...] | None = None
    notes: tuple[NoteState, ...] | None = None
    group: DeclRef | None = None
    feature: DeclRef | None = None
    description: str | None = None
    payload: TypeExpressionState | None = None
