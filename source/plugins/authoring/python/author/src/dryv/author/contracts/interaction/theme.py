"""Typed authored interaction theme contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, TypeAlias

from dryv.author.contracts.foundation.common import DeclRef, ExplanationState


@dataclass(frozen=True, slots=True)
class ThemeTokenAliasState:
    token: str


@dataclass(frozen=True, slots=True)
class ThemeDimensionState:
    value: float
    unit: Literal["px", "rem"]


@dataclass(frozen=True, slots=True, kw_only=True)
class ThemeShadowState:
    color: str
    offset_x: ThemeDimensionState
    offset_y: ThemeDimensionState
    blur: ThemeDimensionState
    spread: ThemeDimensionState


ThemeTokenValueState: TypeAlias = (
    str
    | float
    | int
    | tuple[str, ...]
    | tuple[float, float, float, float]
    | ThemeDimensionState
    | ThemeShadowState
    | ThemeTokenAliasState
)


@dataclass(frozen=True, slots=True)
class ThemeTokenState:
    kind: Literal[
        "color",
        "dimension",
        "font-family",
        "font-weight",
        "duration",
        "cubic-bezier",
        "number",
        "shadow",
    ]
    value: ThemeTokenValueState


@dataclass(frozen=True, slots=True)
class ThemeRoleRefState:
    token: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ThemeModeState:
    roles: dict[str, ThemeRoleRefState]
    color_scheme: Literal["light", "dark"] | None = None
    contrast: Literal["standard", "more"] | None = None
    density: Literal["comfortable", "compact"] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ThemeState:
    group: DeclRef | None = None
    tags: tuple[str, ...] | None = None
    explanations: tuple[ExplanationState, ...] | None = None
    description: str | None = None
    tokens: dict[str, ThemeTokenState]
    roles: dict[str, ThemeRoleRefState]
    modes: dict[str, ThemeModeState] = field(default_factory=dict)
