from __future__ import annotations

from collections.abc import Mapping
from typing import Literal, TypeAlias

from dryv.author.contracts import (
    ExplanationState,
    ThemeDimensionState,
    ThemeModeState,
    ThemeRoleRefState,
    ThemeShadowState,
    ThemeState,
    ThemeTokenAliasState,
    ThemeTokenState,
)
from dryv.author.modules.foundation.core import Declaration, MetadataMixin, require_text

ThemeRole: TypeAlias = Literal[
    "content.primary",
    "content.inverse",
    "surface.background",
    "surface.elevated",
    "action.primary",
    "action.danger",
    "border.default",
    "focus.indicator",
    "content.muted",
    "surface.sunken",
    "surface.glass",
    "surface.glassStrong",
    "border.glass",
    "action.accent",
    "status.success",
]


class _TokenApi:
    @staticmethod
    def color(value: str) -> ThemeTokenState:
        return ThemeTokenState("color", require_text(value, "color token"))

    @staticmethod
    def dimension(value: float, unit: Literal["px", "rem"] = "px") -> ThemeTokenState:
        return ThemeTokenState("dimension", ThemeDimensionState(value, unit))

    @staticmethod
    def font_family(*values: str) -> ThemeTokenState:
        return ThemeTokenState(
            "font-family", tuple(require_text(value, "font family") for value in values)
        )

    @staticmethod
    def font_weight(value: int) -> ThemeTokenState:
        return ThemeTokenState("font-weight", value)

    @staticmethod
    def duration(milliseconds: int) -> ThemeTokenState:
        return ThemeTokenState("duration", milliseconds)

    @staticmethod
    def cubic_bezier(x1: float, y1: float, x2: float, y2: float) -> ThemeTokenState:
        return ThemeTokenState("cubic-bezier", (x1, y1, x2, y2))

    @staticmethod
    def number(value: float) -> ThemeTokenState:
        return ThemeTokenState("number", value)

    @staticmethod
    def shadow(
        *,
        color: str,
        offset_x: ThemeDimensionState,
        offset_y: ThemeDimensionState,
        blur: ThemeDimensionState,
        spread: ThemeDimensionState,
    ) -> ThemeTokenState:
        return ThemeTokenState(
            "shadow",
            ThemeShadowState(
                color=color,
                offset_x=offset_x,
                offset_y=offset_y,
                blur=blur,
                spread=spread,
            ),
        )

    @staticmethod
    def alias(
        kind: Literal[
            "color",
            "dimension",
            "font-family",
            "font-weight",
            "duration",
            "cubic-bezier",
            "number",
            "shadow",
        ],
        target: str,
    ) -> ThemeTokenState:
        return ThemeTokenState(kind, ThemeTokenAliasState(require_text(target, "token alias")))


token = _TokenApi()


def theme_mode(
    roles: Mapping[ThemeRole, str],
    *,
    color_scheme: Literal["light", "dark"] | None = None,
    contrast: Literal["standard", "more"] | None = None,
    density: Literal["comfortable", "compact"] | None = None,
) -> ThemeModeState:
    return ThemeModeState(
        roles={
            role: ThemeRoleRefState(require_text(value, "theme role token"))
            for role, value in roles.items()
        },
        color_scheme=color_scheme,
        contrast=contrast,
        density=density,
    )


class ThemeDeclaration(Declaration, MetadataMixin):
    def __init__(
        self,
        tokens: Mapping[str, ThemeTokenState],
        roles: Mapping[ThemeRole, str],
        modes: Mapping[str, ThemeModeState] | None = None,
    ) -> None:
        super().__init__("theme")
        self._tokens = dict(tokens)
        self._roles = {
            role: ThemeRoleRefState(require_text(value, "theme role token"))
            for role, value in roles.items()
        }
        self._modes = dict(modes or {})
        self._description: str | None = None
        self._tags: tuple[str, ...] = ()
        self._explanations: list[ExplanationState] = []

    def description(self, value: str) -> ThemeDeclaration:
        self._description = require_text(value, "theme description")
        return self

    def to_state(self) -> ThemeState:
        return ThemeState(
            group=self._owner_group(),
            tags=self._metadata_tags(),
            explanations=self._metadata_explanations(),
            description=self._description,
            tokens=dict(sorted(self._tokens.items())),
            roles=dict(sorted(self._roles.items())),
            modes=dict(sorted(self._modes.items())),
        )


def theme(
    tokens: Mapping[str, ThemeTokenState],
    roles: Mapping[ThemeRole, str],
    modes: Mapping[str, ThemeModeState] | None = None,
) -> ThemeDeclaration:
    return ThemeDeclaration(tokens, roles, modes)
