"""Typed authored schema projection contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from dryv.author.contracts.foundation.common import DeclRef
from dryv.author.contracts.persistence.storage import StorageState
from dryv.author.contracts.schema.fields import FieldArrayState


@dataclass(frozen=True, slots=True, kw_only=True)
class SchemaFacetsState:
    storage: StorageState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ProjectionUsageState:
    optional: bool | None = None
    nullable: bool | None = None
    array: Literal[False] | FieldArrayState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ProjectionSelectionState:
    """Authored projection selection; the compiler resolves it into canonical fields."""

    source: DeclRef
    purpose: Literal["read", "create", "edit", "find", "custom"]
    policies: tuple[DeclRef, ...] | None = None
    pick: tuple[str, ...] | None = None
    omit: tuple[str, ...] | None = None
    rename: dict[str, str] = field(default_factory=dict)
    # More output names for one picked source field; a FIND projection has one per operator.
    also: dict[str, tuple[str, ...]] = field(default_factory=dict)
    usage: dict[str, ProjectionUsageState] = field(default_factory=dict)
