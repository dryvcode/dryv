"""Typed authored behavior policy contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from dryv.author.contracts.foundation.common import DeclRef, ExplanationState, PolicyRole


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
    explanations: tuple[ExplanationState, ...] | None = None
    description: str | None = None
    context: PolicyContextState | None = None
    rule: DeclRef | None = None
    decides: DeclRef | None = None
    custom: Literal[True] | None = None
    includes: tuple[DeclRef, ...] | None = None
