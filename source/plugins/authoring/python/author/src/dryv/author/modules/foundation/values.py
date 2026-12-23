"""Typed values authoring contracts and construction."""

from __future__ import annotations

from builtins import float as Float
from copy import copy
from dataclasses import dataclass, field, replace
from enum import Enum
from math import isfinite
from typing import (
    TYPE_CHECKING,
    Generic,
    Literal,
    Self,
    TypeVar,
    cast,
)

from dryv.author.contracts import (
    CanonicalValue,
)
from dryv.author.contracts.foundation.common import LengthState, PatternState, RangeState
from dryv.author.contracts.foundation.metadata import KindChoice
from dryv.author.contracts.foundation.normalization import StringNormalizationState
from dryv.author.modules.foundation.core import AuthoringError, Ref
from dryv.author.modules.foundation.metadata import explanation_kind
from dryv.author.modules.foundation.properties import (
    EnumProperty,
    NumberProperty,
    PropertyDeclaration,
    StringProperty,
    TemporalProperty,
)
from dryv.author.modules.foundation.rules import Length, Pattern, Range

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


class Unset:
    """Distinguishes an omitted modifier from explicitly clearing its value."""


UNSET = Unset()


@dataclass
class PropertyBinding:
    owner: type[object] | None = None
    ref: Ref | None = None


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
    _ancestors: tuple[PropertyDeclaration, ...] = field(default=(), compare=False, repr=False)
    _variant_name: str | None = None
    _value_type: type[object] | None = None
    _binding: PropertyBinding = field(default_factory=PropertyBinding, compare=False, repr=False)

    def __get__(self, instance: object, owner: type[object]) -> Property[T]:
        from dryv.author.modules.foundation.property import Property

        if self._binding.owner is not owner or self._binding.ref is None:
            raise AuthoringError("Property members require registration on their owning family")
        return Property(self._binding.ref, self._shape)

    def _with_declaration(self, declaration: PropertyDeclaration) -> Self:
        return replace(self, declaration=declaration, _binding=PropertyBinding())

    def __call__(self, *, description: str | None = None) -> Self:
        """A variant of this rule: `text(length=...)` inside a class written on `text`."""
        spec = self.derive()
        return spec if description is None else spec.description(description)

    def derives_from(self, base: PropertyDeclaration) -> bool:
        return any(parent is base for parent in self._ancestors)

    def derive(self, *, name: str | None = None) -> Self:
        from dryv.author.modules.foundation.core import require_scoped_key

        if name is not None:
            require_scoped_key(name, "derived property name")
        return replace(
            self,
            declaration=PropertyCopy.of(self.declaration),
            _ancestors=(*self._ancestors, self.declaration),
            _variant_name=name,
            _binding=PropertyBinding(),
        )

    def description(self, value: str) -> Self:
        return self._with_declaration(PropertyCopy.of(self.declaration).description(value))

    def examples(self, *values: T) -> Self:
        return self._with_declaration(
            PropertyCopy.of(self.declaration).examples(*(canonical_literal(v) for v in values)),
        )

    def tags(self, *values: str) -> Self:
        return self._with_declaration(PropertyCopy.of(self.declaration).tags(*values))

    def roles(self, *values: str) -> Self:
        return self._with_declaration(PropertyCopy.of(self.declaration).roles(*values))

    def notes(self, kind: KindChoice, text: str) -> Self:
        return self._with_declaration(
            PropertyCopy.of(self.declaration).notes(explanation_kind(kind), text),
        )

    def deprecated(
        self, *, since: str, reason: str, replaced_by: Property[T] | None = None
    ) -> Self:
        return self._with_declaration(
            PropertyCopy.of(self.declaration).deprecated(
                since=since,
                reason=reason,
                replaced_by=None if replaced_by is None else replaced_by.ref,
            ),
        )

    def removed(self, *, since: str, reason: str, replaced_by: Property[T] | None = None) -> Self:
        return self._with_declaration(
            PropertyCopy.of(self.declaration).removed(
                since=since,
                reason=reason,
                replaced_by=None if replaced_by is None else replaced_by.ref,
            ),
        )


class StringSpec(PropertySpec[str]):
    def normalize(self, value: StringNormalizationState | None) -> Self:
        if not isinstance(self.declaration, StringProperty) or self.declaration._kind != "text":
            raise AuthoringError("normalization requires a text property")
        if value is not None and (
            not isinstance(value, StringNormalizationState) or value.trim is not True
        ):
            raise AuthoringError("normalization requires Normalize.trim() or None")
        declaration = PropertyCopy.of(self.declaration)
        declaration._normalization = value
        return self._with_declaration(declaration)

    def __call__(
        self,
        *,
        length: Length | None = None,
        pattern: Pattern | None = None,
        description: str | None = None,
    ) -> Self:
        spec = self.derive()
        if length is not None:
            spec = spec.length(**length.given())
        if pattern is not None:
            spec = spec.pattern(**pattern.given())
        return spec if description is None else spec.description(description)

    def length(
        self,
        exact: int | Unset | None = UNSET,
        *,
        min: int | Unset | None = UNSET,
        max: int | Unset | None = UNSET,
    ) -> Self:
        if not isinstance(self.declaration, StringProperty):
            raise AuthoringError("length requires a string property")
        previous = self.declaration._length or LengthState()
        resolved = LengthState(
            exact=previous.exact if isinstance(exact, Unset) else exact,
            min=previous.min if isinstance(min, Unset) else min,
            max=previous.max if isinstance(max, Unset) else max,
        )
        declaration = PropertyCopy.of(self.declaration)
        declaration._length = (
            None
            if resolved == LengthState()
            else declaration.length(resolved.exact, min=resolved.min, max=resolved.max)._length
        )
        return self._with_declaration(declaration)

    def pattern(
        self,
        *,
        match: tuple[str, ...] | Unset | None = UNSET,
        starts: tuple[str, ...] | Unset | None = UNSET,
        ends: tuple[str, ...] | Unset | None = UNSET,
        allow: tuple[str, ...] | Unset | None = UNSET,
        deny: tuple[str, ...] | Unset | None = UNSET,
    ) -> Self:
        if not isinstance(self.declaration, StringProperty):
            raise AuthoringError("pattern requires a string property")
        previous = self.declaration._pattern or PatternState()
        resolved = PatternState(
            match=previous.match if isinstance(match, Unset) else match,
            starts=previous.starts if isinstance(starts, Unset) else starts,
            ends=previous.ends if isinstance(ends, Unset) else ends,
            allow=previous.allow if isinstance(allow, Unset) else allow,
            deny=previous.deny if isinstance(deny, Unset) else deny,
        )
        declaration = PropertyCopy.of(self.declaration)
        declaration._pattern = (
            None
            if resolved == PatternState()
            else declaration.pattern(
                match=resolved.match,
                starts=resolved.starts,
                ends=resolved.ends,
                allow=resolved.allow,
                deny=resolved.deny,
            )._pattern
        )
        return self._with_declaration(declaration)


class NumberSpec(PropertySpec[Numeric], Generic[Numeric]):
    def format(self, value: str) -> Self:
        if not isinstance(self.declaration, NumberProperty):
            raise AuthoringError("numeric format requires a number property")
        return self._with_declaration(PropertyCopy.of(self.declaration).format(value))

    def __call__(self, *, range: Range | None = None, description: str | None = None) -> Self:
        spec = self.derive()
        if range is not None:
            spec = spec.range(**range.given())
        return spec if description is None else spec.description(description)

    def range(
        self,
        *,
        min: int | float | Unset | None = UNSET,
        max: int | float | Unset | None = UNSET,
    ) -> Self:
        if not isinstance(self.declaration, NumberProperty):
            raise AuthoringError("range requires a number property")
        previous = self.declaration._range or RangeState()
        resolved = RangeState(
            min=previous.min if isinstance(min, Unset) else min,
            max=previous.max if isinstance(max, Unset) else max,
        )
        declaration = PropertyCopy.of(self.declaration)
        declaration._range = (
            None
            if resolved == RangeState()
            else declaration.range(min=resolved.min, max=resolved.max)._range
        )
        return self._with_declaration(declaration)

    def multiple_of(self, value: int | Float) -> Self:
        if not isinstance(self.declaration, NumberProperty):
            raise AuthoringError("multiple_of requires a number property")
        return self._with_declaration(PropertyCopy.of(self.declaration).multiple_of(value))


class EnumSpec(PropertySpec[E], Generic[E]):
    def ordered(self, value: bool = True) -> Self:
        if not isinstance(self.declaration, EnumProperty):
            raise AuthoringError("ordered requires an enum property")
        return self._with_declaration(PropertyCopy.of(self.declaration).ordered(value))


class TemporalSpec(PropertySpec[str]):
    def precision(self, value: Literal["second", "millisecond", "microsecond"]) -> Self:
        if not isinstance(self.declaration, TemporalProperty):
            raise AuthoringError("precision requires a temporal property")
        return self._with_declaration(PropertyCopy.of(self.declaration).precision(value))

    def between(
        self,
        *,
        min: str | Calculation[str] | None = None,
        max: str | Calculation[str] | None = None,
    ) -> Self:
        if not isinstance(self.declaration, TemporalProperty):
            raise AuthoringError("between requires a temporal property")
        return self._with_declaration(
            PropertyCopy.of(self.declaration).range(
                min=min if isinstance(min, str) or min is None else min.ref,
                max=max if isinstance(max, str) or max is None else max.ref,
            ),
        )

    def past(self, value: Literal[True] | TemporalOffset = True) -> Self:
        from dryv.author.modules.foundation.temporal import offset_state

        if not isinstance(self.declaration, TemporalProperty):
            raise AuthoringError("past requires a temporal property")
        return self._with_declaration(
            PropertyCopy.of(self.declaration).past(True if value is True else offset_state(value)),
        )

    def future(self, value: Literal[True] | TemporalOffset = True) -> Self:
        from dryv.author.modules.foundation.temporal import offset_state

        if not isinstance(self.declaration, TemporalProperty):
            raise AuthoringError("future requires a temporal property")
        return self._with_declaration(
            PropertyCopy.of(self.declaration).future(
                True if value is True else offset_state(value)
            ),
        )

    def zone(self, value: str) -> Self:
        if not isinstance(self.declaration, TemporalProperty):
            raise AuthoringError("zone requires a temporal property")
        return self._with_declaration(PropertyCopy.of(self.declaration).time_zone(value))


@dataclass(frozen=True)
class PropertyInfo:
    ref: Ref
    _shape: type[Schema] | None = None


class FilePropertySpec(PropertySpec[bytes]):
    """A file property, whose size in bytes may be limited."""

    def size(self, *, max: int) -> Self:
        """The largest number of bytes accepted."""
        from dryv.author.modules.foundation.properties import FileProperty

        if not isinstance(self.declaration, FileProperty):
            raise AuthoringError("size(max=...) is written on the file property itself")
        self.declaration.limit(max)
        return self
