"""Typed values authoring contracts and construction."""

from __future__ import annotations

from builtins import float as Float
from copy import copy
from dataclasses import dataclass
from enum import Enum
from math import isfinite
from typing import (
    TYPE_CHECKING,
    Generic,
    Literal,
    TypeVar,
    cast,
)

from dryv.author.contracts import (
    CanonicalValue,
)
from dryv.author.contracts.foundation.metadata import KindChoice
from dryv.author.modules.foundation.core import AuthoringError, Ref
from dryv.author.modules.foundation.metadata import explanation_kind
from dryv.author.modules.foundation.properties import (
    EnumProperty,
    NumberProperty,
    PropertyDeclaration,
    StringProperty,
    TemporalProperty,
)

if TYPE_CHECKING:
    from dryv.author.modules.behavior.handles import Calculation
    from dryv.author.modules.foundation.temporal import TemporalOffset
    from dryv.author.modules.schema.fields import Composite, Schema

if TYPE_CHECKING:
    from dryv.author.modules.foundation.property import Property

T = TypeVar("T")

Projected = TypeVar("Projected")

Element = TypeVar("Element")

K = TypeVar("K", bound=str)

V = TypeVar("V")

A = TypeVar("A")

B = TypeVar("B")

C = TypeVar("C", bound="Composite")

LiteralValue = TypeVar("LiteralValue", bound=str | int | float | bool | None)

Numeric = TypeVar("Numeric", int, Float)

E = TypeVar("E", bound=Enum)

PropertyDeclarationType = TypeVar("PropertyDeclarationType", bound=PropertyDeclaration)

S = TypeVar("S", bound="Schema")


def canonical_literal(value: object) -> CanonicalValue:
    if isinstance(value, Enum):
        return canonical_literal(value.value)
    if value is None or isinstance(value, (bool, int, float, str)):
        if isinstance(value, float) and not isfinite(value):
            raise AuthoringError("Literal numbers must be finite")
        return value
    if isinstance(value, (list, tuple)):
        return [canonical_literal(item) for item in cast(list[object] | tuple[object, ...], value)]
    if isinstance(value, dict):
        result: dict[str, CanonicalValue] = {}
        for key, item in cast(dict[object, object], value).items():
            if not isinstance(key, str):
                raise AuthoringError("Literal object keys must be strings")
            result[key] = canonical_literal(item)
        return result
    raise AuthoringError("Values must be canonical literals")


class PropertyCopy(PropertyDeclaration):
    @staticmethod
    def of(value: PropertyDeclarationType) -> PropertyDeclarationType:
        result = copy(value)
        result._explanations = list(value._explanations)
        return result


@dataclass(frozen=True)
class PropertySpec(Generic[T]):
    declaration: PropertyDeclaration
    _shape: type[Schema] | None = None

    def description(self, value: str) -> PropertySpec[T]:
        return PropertySpec(
            PropertyCopy.of(self.declaration).description(value), _shape=self._shape
        )

    def examples(self, *values: T) -> PropertySpec[T]:
        return PropertySpec(
            PropertyCopy.of(self.declaration).examples(*(canonical_literal(v) for v in values)),
            _shape=self._shape,
        )

    def tags(self, *values: str) -> PropertySpec[T]:
        return PropertySpec(PropertyCopy.of(self.declaration).tags(*values), _shape=self._shape)

    def explain(self, kind: KindChoice, text: str) -> PropertySpec[T]:
        return PropertySpec(
            PropertyCopy.of(self.declaration).explain(explanation_kind(kind), text),
            _shape=self._shape,
        )

    def deprecated(
        self, *, since: str, reason: str, replaced_by: Property[T] | None = None
    ) -> PropertySpec[T]:
        return PropertySpec(
            PropertyCopy.of(self.declaration).deprecated(
                since=since,
                reason=reason,
                replaced_by=None if replaced_by is None else replaced_by.ref,
            ),
            _shape=self._shape,
        )

    def removed(
        self, *, since: str, reason: str, replaced_by: Property[T] | None = None
    ) -> PropertySpec[T]:
        return PropertySpec(
            PropertyCopy.of(self.declaration).removed(
                since=since,
                reason=reason,
                replaced_by=None if replaced_by is None else replaced_by.ref,
            ),
            _shape=self._shape,
        )

    def length(
        self: PropertySpec[str],
        exact: int | None = None,
        *,
        min: int | None = None,
        max: int | None = None,
    ) -> PropertySpec[str]:
        if not isinstance(self.declaration, StringProperty):
            raise AuthoringError("length requires a string property")
        return PropertySpec(
            PropertyCopy.of(self.declaration).length(exact, min=min, max=max), _shape=self._shape
        )

    def pattern(
        self: PropertySpec[str],
        *,
        match: tuple[str, ...] | None = None,
        starts: tuple[str, ...] | None = None,
        ends: tuple[str, ...] | None = None,
        allow: tuple[str, ...] | None = None,
        deny: tuple[str, ...] | None = None,
    ) -> PropertySpec[str]:
        if not isinstance(self.declaration, StringProperty):
            raise AuthoringError("pattern requires a string property")
        return PropertySpec(
            PropertyCopy.of(self.declaration).pattern(
                match=match, starts=starts, ends=ends, allow=allow, deny=deny
            ),
            _shape=self._shape,
        )

    def format(self: PropertySpec[Numeric], value: str) -> PropertySpec[Numeric]:
        if not isinstance(self.declaration, NumberProperty):
            raise AuthoringError("numeric format requires a number property")
        return PropertySpec(PropertyCopy.of(self.declaration).format(value), _shape=self._shape)

    def range(
        self: PropertySpec[Numeric],
        *,
        min: int | float | None = None,
        max: int | float | None = None,
    ) -> PropertySpec[Numeric]:
        if not isinstance(self.declaration, NumberProperty):
            raise AuthoringError("range requires a number property")
        return PropertySpec(
            PropertyCopy.of(self.declaration).range(min=min, max=max), _shape=self._shape
        )

    def multiple_of(self: PropertySpec[Numeric], value: int | float) -> PropertySpec[Numeric]:
        if not isinstance(self.declaration, NumberProperty):
            raise AuthoringError("multiple_of requires a number property")
        return PropertySpec(
            PropertyCopy.of(self.declaration).multiple_of(value), _shape=self._shape
        )

    def ordered(self, value: bool = True) -> PropertySpec[T]:
        if not isinstance(self.declaration, EnumProperty):
            raise AuthoringError("ordered requires an enum property")
        return PropertySpec(PropertyCopy.of(self.declaration).ordered(value), _shape=self._shape)

    def precision(
        self: PropertySpec[str], value: Literal["second", "millisecond", "microsecond"]
    ) -> PropertySpec[str]:
        if not isinstance(self.declaration, TemporalProperty):
            raise AuthoringError("precision requires a temporal property")
        return PropertySpec(PropertyCopy.of(self.declaration).precision(value), _shape=self._shape)

    def between(
        self: PropertySpec[str],
        *,
        min: str | Calculation[str] | None = None,
        max: str | Calculation[str] | None = None,
    ) -> PropertySpec[str]:
        if not isinstance(self.declaration, TemporalProperty):
            raise AuthoringError("between requires a temporal property")
        return PropertySpec(
            PropertyCopy.of(self.declaration).range(
                min=min if isinstance(min, str) or min is None else min.ref,
                max=max if isinstance(max, str) or max is None else max.ref,
            ),
            _shape=self._shape,
        )

    def past(
        self: PropertySpec[str], value: Literal[True] | TemporalOffset = True
    ) -> PropertySpec[str]:
        from dryv.author.modules.foundation.temporal import offset_state

        if not isinstance(self.declaration, TemporalProperty):
            raise AuthoringError("past requires a temporal property")
        return PropertySpec(
            PropertyCopy.of(self.declaration).past(True if value is True else offset_state(value)),
            _shape=self._shape,
        )

    def future(
        self: PropertySpec[str], value: Literal[True] | TemporalOffset = True
    ) -> PropertySpec[str]:
        from dryv.author.modules.foundation.temporal import offset_state

        if not isinstance(self.declaration, TemporalProperty):
            raise AuthoringError("future requires a temporal property")
        return PropertySpec(
            PropertyCopy.of(self.declaration).future(
                True if value is True else offset_state(value)
            ),
            _shape=self._shape,
        )

    def zone(self: PropertySpec[str], value: str) -> PropertySpec[str]:
        if not isinstance(self.declaration, TemporalProperty):
            raise AuthoringError("zone requires a temporal property")
        return PropertySpec(PropertyCopy.of(self.declaration).time_zone(value), _shape=self._shape)


@dataclass(frozen=True)
class PropertyInfo:
    ref: Ref
    _shape: type[Schema] | None = None
