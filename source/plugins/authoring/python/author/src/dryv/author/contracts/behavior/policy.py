"""Typed authored behavior policy contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from dryv.author.contracts.foundation.common import DeclRef, NoteState, PolicyRole


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicyContextState:
    requires: dict[str, DeclRef] | None = None
    provides: dict[str, DeclRef] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicyState:
    role: PolicyRole | None = None
    group: DeclRef | None = None
    feature: DeclRef | None = None
    tags: tuple[str, ...] | None = None
    roles: tuple[str, ...] | None = None
    notes: tuple[NoteState, ...] | None = None
    description: str | None = None
    context: PolicyContextState | None = None
    rule: DeclRef | None = None
    decides: DeclRef | None = None
    custom: Literal[True] | None = None
    includes: tuple[DeclRef, ...] | None = None
