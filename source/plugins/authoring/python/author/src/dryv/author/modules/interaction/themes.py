"""Typed theme tokens; aliases reference authored tokens, never unchecked names."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Generic, Literal, Self, TypeVar

from dryv.author.contracts import ThemeState, ThemeTokenState
from dryv.author.contracts.foundation.metadata import KindChoice
from dryv.author.modules.foundation.core import AuthoringError, Ref
from dryv.author.modules.foundation.metadata import explanation_kind
from dryv.author.modules.interaction.theme import ThemeDeclaration as _ThemeDeclaration
from dryv.author.modules.interaction.theme import ThemeRole, theme, theme_mode, token

T = TypeVar("T")
Alias = TypeVar("Alias")


class Color: ...


class Dimension: ...


class Font: ...


class Weight: ...


class Duration: ...


class Easing: ...


class Number: ...


class Shadow: ...


class Tokens:
    def __init_subclass__(cls) -> None:
        if cls.__bases__ != (Tokens,):
            raise AuthoringError("Tokens require a direct Tokens subclass")

    def __new__(cls) -> Self:
        raise TypeError("Tokens are declarations")


class TokenInfo:
    name = ""
    owner: type[Tokens] | None = None

    def _state(self, collection: type[Tokens], seen: frozenset[TokenInfo]) -> ThemeTokenState:
        raise NotImplementedError


class Token(TokenInfo, Generic[T]):
    def __new__(cls) -> Self:
        raise TypeError("Use Token factories instead of serialized token state")

    @classmethod
    def _create(cls, value: ThemeTokenState | Callable[[], Token[T]]) -> Self:
        result = object.__new__(cls)
        result._value = value
        return result

    _value: ThemeTokenState | Callable[[], Token[T]]

    def __set_name__(self, owner: type[Tokens], name: str) -> None:
        if self.owner is not None:
            raise AuthoringError("Theme token cannot be reused")
        self.owner, self.name = owner, name

    def _state(
        self, collection: type[Tokens], seen: frozenset[TokenInfo] = frozenset()
    ) -> ThemeTokenState:
        current = self
        visited = set(seen)
        first_target: Token[T] | None = None
        while True:
            if current.owner is not collection:
                raise AuthoringError("Theme token is not in this collection")
            if current in visited:
                raise AuthoringError("Theme token alias cycle")
            visited.add(current)
            if isinstance(current._value, ThemeTokenState):
                return (
                    current._value
                    if first_target is None
                    else token.alias(current._value.kind, first_target.name)
                )
            target = current._value()
            if first_target is None:
                first_target = target
            current = target

    @staticmethod
    def color(value: str) -> Token[Color]:
        return Token[Color]._create(token.color(value))

    @staticmethod
    def dimension(value: float, unit: Literal["px", "rem"] = "px") -> Token[Dimension]:
        return Token[Dimension]._create(token.dimension(value, unit))

    @staticmethod
    def font(*values: str) -> Token[Font]:
        return Token[Font]._create(token.font_family(*values))

    @staticmethod
    def weight(value: int) -> Token[Weight]:
        return Token[Weight]._create(token.font_weight(value))

    @staticmethod
    def duration(milliseconds: int) -> Token[Duration]:
        return Token[Duration]._create(token.duration(milliseconds))

    @staticmethod
    def easing(x1: float, y1: float, x2: float, y2: float) -> Token[Easing]:
        return Token[Easing]._create(token.cubic_bezier(x1, y1, x2, y2))

    @staticmethod
    def number(value: float) -> Token[Number]:
        return Token[Number]._create(token.number(value))

    @staticmethod
    def shadow(
        *,
        color: str,
        x: float,
        y: float,
        blur: float,
        spread: float,
        unit: Literal["px", "rem"] = "px",
    ) -> Token[Shadow]:
        from dryv.author.contracts import ThemeDimensionState

        return Token[Shadow]._create(
            token.shadow(
                color=color,
                offset_x=ThemeDimensionState(x, unit),
                offset_y=ThemeDimensionState(y, unit),
                blur=ThemeDimensionState(blur, unit),
                spread=ThemeDimensionState(spread, unit),
            )
        )

    @staticmethod
    def alias(target: Token[Alias] | Callable[[], Token[Alias]]) -> Token[Alias]:
        return Token[Alias]._create(target if callable(target) else lambda: target)


class TokenCodec(TokenInfo):
    @staticmethod
    def state(value: TokenInfo, collection: type[Tokens]) -> ThemeTokenState:
        return value._state(collection, frozenset())


@dataclass(frozen=True)
class Mode:
    roles: Mapping[ThemeRole, Token[Color]]
    scheme: Literal["light", "dark"] | None = None
    contrast: Literal["standard", "more"] | None = None
    density: Literal["comfortable", "compact"] | None = None


class Theme:
    def __init__(
        self,
        collection: type[Tokens],
        *,
        roles: Mapping[ThemeRole, Token[Color]],
        modes: Mapping[str, Mode] | None = None,
    ) -> None:
        if collection.__bases__ != (Tokens,):
            raise AuthoringError("Theme requires a direct Tokens subclass")
        self.collection = collection
        self.roles = dict(roles)
        self.modes = dict(modes or {})
        self.ref: Ref | None = None
        self.raw = ThemeDeclaration(self)

    def description(self, text: str) -> Self:
        self.raw.description(text)
        return self

    def tags(self, *values: str) -> Self:
        self.raw.tags(*values)
        return self

    def explain(self, kind: KindChoice, text: str) -> Self:
        self.raw.explain(explanation_kind(kind), text)
        return self

    def reference(self) -> Ref:
        if self.ref is None:
            raise AuthoringError("Theme must be registered")
        return self.ref


class ThemeDeclaration(_ThemeDeclaration):
    def __init__(self, authored: Theme) -> None:
        super().__init__({}, {})
        self.authored = authored

    def to_state(self) -> ThemeState:
        from dataclasses import replace

        value = self.authored
        declared = {
            name: item
            for name, item in vars(value.collection).items()
            if isinstance(item, TokenInfo)
        }

        def roles(items: Mapping[ThemeRole, Token[Color]]) -> dict[ThemeRole, str]:
            for item in items.values():
                TokenCodec.state(item, value.collection)
                if TokenCodec.state(item, value.collection).kind != "color":
                    raise AuthoringError("Theme roles require color tokens")
            return {role: item.name for role, item in items.items()}

        # Use existing SDK lowering while retaining this registration's identity and metadata.
        raw = theme(
            {name: TokenCodec.state(item, value.collection) for name, item in declared.items()},
            roles(value.roles),
            {
                name: theme_mode(
                    roles(mode.roles),
                    color_scheme=mode.scheme,
                    contrast=mode.contrast,
                    density=mode.density,
                )
                for name, mode in value.modes.items()
            },
        )
        return replace(
            raw.to_state(),
            group=self._owner_group(),
            tags=self._metadata_tags(),
            explanations=self._metadata_explanations(),
            description=self._description,
        )


__all__ = [
    "Color",
    "Dimension",
    "Duration",
    "Easing",
    "Font",
    "Mode",
    "Number",
    "Shadow",
    "Theme",
    "Token",
    "Tokens",
    "Weight",
]
