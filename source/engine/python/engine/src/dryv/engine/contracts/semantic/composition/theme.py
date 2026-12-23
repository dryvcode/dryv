from __future__ import annotations

from typing import Annotated, Literal, TypeAlias

from pydantic import Field, field_validator, model_validator

from dryv.engine.contracts.semantic.composition.colors import normalise
from dryv.engine.contracts.semantic.foundation.common import ContractModel, SemanticMetadata
from dryv.engine.contracts.semantic.foundation.refs import GroupRef


class ThemeTokenAlias(ContractModel):
    token: str = Field(min_length=1)


class ThemeDimension(ContractModel):
    value: float
    unit: Literal["px", "rem"]


class ThemeShadowValue(ContractModel):
    color: str

    @field_validator("color")
    @classmethod
    def validate_shadow_colour(cls, value: str) -> str:
        return _check_colour(value)

    offset_x: ThemeDimension
    offset_y: ThemeDimension
    blur: ThemeDimension
    spread: ThemeDimension


def _check_colour(value: str) -> str:
    normalise(value)  # raises a ValueError that names the accepted notations
    return value


class ColorThemeToken(ContractModel):
    kind: Literal["color"] = "color"
    value: str | ThemeTokenAlias

    @field_validator("value")
    @classmethod
    def validate_color(cls, value: str | ThemeTokenAlias) -> str | ThemeTokenAlias:
        if isinstance(value, str):
            _check_colour(value)
        return value


class DimensionThemeToken(ContractModel):
    kind: Literal["dimension"] = "dimension"
    value: ThemeDimension | ThemeTokenAlias


class FontFamilyThemeToken(ContractModel):
    kind: Literal["font-family"] = "font-family"
    value: list[str] | ThemeTokenAlias

    @field_validator("value")
    @classmethod
    def validate_family(cls, value: list[str] | ThemeTokenAlias) -> list[str] | ThemeTokenAlias:
        if isinstance(value, list) and (not value or any(not item for item in value)):
            raise ValueError("font-family tokens require non-empty family names")
        return value


class FontWeightThemeToken(ContractModel):
    kind: Literal["font-weight"] = "font-weight"
    value: int | ThemeTokenAlias

    @field_validator("value")
    @classmethod
    def validate_weight(cls, value: int | ThemeTokenAlias) -> int | ThemeTokenAlias:
        if isinstance(value, int) and not 1 <= value <= 1000:
            raise ValueError("font-weight tokens must be between 1 and 1000")
        return value


class DurationThemeToken(ContractModel):
    kind: Literal["duration"] = "duration"
    value: int | ThemeTokenAlias

    @field_validator("value")
    @classmethod
    def validate_duration(cls, value: int | ThemeTokenAlias) -> int | ThemeTokenAlias:
        if isinstance(value, int) and value < 0:
            raise ValueError("duration tokens must be non-negative milliseconds")
        return value


class CubicBezierThemeToken(ContractModel):
    kind: Literal["cubic-bezier"] = "cubic-bezier"
    value: tuple[float, float, float, float] | ThemeTokenAlias

    @field_validator("value", mode="before")
    @classmethod
    def coordinates(cls, value: object) -> object:
        """JSON and YAML decode fixed-length coordinates as lists."""
        return tuple(value) if isinstance(value, list) else value


class NumberThemeToken(ContractModel):
    kind: Literal["number"] = "number"
    value: float | ThemeTokenAlias


class ShadowThemeToken(ContractModel):
    kind: Literal["shadow"] = "shadow"
    value: ThemeShadowValue | ThemeTokenAlias


ThemeToken: TypeAlias = Annotated[
    ColorThemeToken
    | DimensionThemeToken
    | FontFamilyThemeToken
    | FontWeightThemeToken
    | DurationThemeToken
    | CubicBezierThemeToken
    | NumberThemeToken
    | ShadowThemeToken,
    Field(discriminator="kind"),
]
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


class ThemeRoleRef(ContractModel):
    token: str = Field(min_length=1)


class ThemeMode(ContractModel):
    color_scheme: Literal["light", "dark"] | None = None
    contrast: Literal["standard", "more"] | None = None
    density: Literal["comfortable", "compact"] | None = None
    roles: dict[ThemeRole, ThemeRoleRef] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_selector(self) -> ThemeMode:
        if self.color_scheme is None and self.contrast is None and self.density is None:
            raise ValueError("theme mode requires a color scheme, contrast, or density selector")
        return self


class Theme(SemanticMetadata):
    group: GroupRef
    description: str | None = None
    tokens: dict[str, ThemeToken] = Field(min_length=1)
    roles: dict[ThemeRole, ThemeRoleRef] = Field(min_length=1)
    modes: dict[str, ThemeMode] = Field(default_factory=dict)

    @field_validator("tokens", "modes")
    @classmethod
    def validate_names(cls, value: dict[str, object]) -> dict[str, object]:
        if any(
            not name or name.startswith(".") or name.endswith(".") or ".." in name for name in value
        ):
            raise ValueError("theme names must be non-empty dotted identifiers")
        return value

    @model_validator(mode="after")
    def validate_unique_mode_selectors(self) -> Theme:
        selectors = [
            (mode.color_scheme, mode.contrast, mode.density) for mode in self.modes.values()
        ]
        if len(selectors) != len(set(selectors)):
            raise ValueError("theme mode selector combinations must be unique")
        return self
