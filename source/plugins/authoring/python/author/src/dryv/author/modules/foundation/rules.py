"""Groups of options a property takes by keyword: `length=Length(min=1, max=80)`."""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any


@dataclass(frozen=True, kw_only=True)
class Rule:
    def given(self) -> dict[str, Any]:
        """The parts that were set; the rest keep what the parent rule says."""
        return {
            part.name: getattr(self, part.name)
            for part in fields(self)
            if getattr(self, part.name) is not None
        }


@dataclass(frozen=True, kw_only=True)
class Length(Rule):
    exact: int | None = None
    min: int | None = None
    max: int | None = None


@dataclass(frozen=True, kw_only=True)
class Pattern(Rule):
    match: tuple[str, ...] | None = None
    starts: tuple[str, ...] | None = None
    ends: tuple[str, ...] | None = None
    allow: tuple[str, ...] | None = None
    deny: tuple[str, ...] | None = None


@dataclass(frozen=True, kw_only=True)
class Range(Rule):
    min: int | float | None = None
    max: int | float | None = None


@dataclass(frozen=True, kw_only=True)
class Size(Rule):
    """The most bytes a file may have: `Size(max=megabytes(10))`."""

    max: int | None = None
