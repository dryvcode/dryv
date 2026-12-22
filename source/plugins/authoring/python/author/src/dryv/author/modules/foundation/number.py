"""Typed number authoring contracts and construction."""

from __future__ import annotations

from builtins import float as Float
from typing import Any, Literal, cast, overload

from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.foundation.kind import (
    Decimal,
    Double,
    Integer,
    Money,
    NumberKind,
)
from dryv.author.modules.foundation.kind import Float as FloatKind
from dryv.author.modules.foundation.properties import prop
from dryv.author.modules.foundation.rules import Range
from dryv.author.modules.foundation.values import NumberSpec


class NumberFactory:
    @overload
    def __call__(
        self,
        *,
        kind: type[Integer] | Integer,
        range: Range | None = None,
        bits: int | None = None,
        unsigned: bool | None = None,
        multiple_of: int | Float | None = None,
        description: str | None = None,
    ) -> NumberSpec[int]: ...

    @overload
    def __call__(
        self,
        *,
        kind: type[Money] | Money,
        minor_units: Literal[True],
        currency: str | None = None,
        range: Range | None = None,
        description: str | None = None,
    ) -> NumberSpec[int]: ...

    @overload
    def __call__(
        self,
        *,
        kind: type[Decimal]
        | Decimal
        | type[FloatKind]
        | FloatKind
        | type[Double]
        | Double
        | None = None,
        range: Range | None = None,
        precision: int | None = None,
        scale: int | None = None,
        currency: str | None = None,
        minor_units: Literal[False] = False,
        multiple_of: int | Float | None = None,
        description: str | None = None,
    ) -> NumberSpec[Float]: ...

    @overload
    def __call__(
        self,
        *,
        kind: type[Money] | Money,
        minor_units: Literal[False] = False,
        currency: str | None = None,
        range: Range | None = None,
        precision: int | None = None,
        scale: int | None = None,
        multiple_of: int | Float | None = None,
        description: str | None = None,
    ) -> NumberSpec[Float]: ...

    @overload
    def __call__(
        self,
        *,
        kind: NumberKind | type[NumberKind] | None = None,
        range: Range | None = None,
        bits: int | None = None,
        unsigned: bool | None = None,
        precision: int | None = None,
        scale: int | None = None,
        currency: str | None = None,
        minor_units: bool = False,
        multiple_of: int | Float | None = None,
        description: str | None = None,
    ) -> NumberSpec[int] | NumberSpec[Float]: ...

    def __call__(
        self,
        *,
        kind: NumberKind | type[NumberKind] | None = None,
        range: Range | None = None,
        bits: int | None = None,
        unsigned: bool | None = None,
        precision: int | None = None,
        scale: int | None = None,
        currency: str | None = None,
        minor_units: bool = False,
        multiple_of: int | Float | None = None,
        description: str | None = None,
    ) -> NumberSpec[int] | NumberSpec[Float]:
        """One number in one call: `Property.number(kind=kind.Decimal, precision=12, scale=2)`.

        Only the options of the chosen kind are accepted; a conflicting unit (minor units with a
        scale, a currency on a plain decimal) is an error rather than a silent choice.
        """
        if kind is not None and not (
            isinstance(kind, NumberKind)
            or (isinstance(kind, type) and issubclass(kind, NumberKind))
        ):
            raise AuthoringError(
                f"Property.number takes a number kind such as kind.Integer, not {kind!r}"
            )
        name = None if kind is None else kind.factory
        given = {
            "bits": bits is not None,
            "unsigned": unsigned is not None,
            "precision": precision is not None,
            "scale": scale is not None,
            "currency": currency is not None,
            "minor_units": minor_units,
        }
        allowed = {
            None: set(),
            "float": set(),
            "double": set(),
            "integer": {"bits", "unsigned"},
            "decimal": {"precision", "scale"},
            "money": {"precision", "scale", "currency", "minor_units"},
        }[name]
        for option, present in given.items():
            if present and option not in allowed:
                raise AuthoringError(
                    f"{option} does not apply to {name or 'a plain number'}; "
                    f"it takes {', '.join(sorted(allowed)) or 'no unit options'}"
                )
        if name == "integer":
            spec: NumberSpec[Any] = self.integer(bits=bits, unsigned=unsigned)
        elif name == "decimal":
            if precision is None or scale is None:
                raise AuthoringError("kind.Decimal needs precision and scale")
            spec = self.decimal(precision=precision, scale=scale)
        elif name == "money":
            if minor_units and (precision is not None or scale is not None):
                raise AuthoringError(
                    "Money counts minor units or keeps a scale, not both; "
                    "drop minor_units or precision and scale"
                )
            if not minor_units and (precision is None or scale is None):
                raise AuthoringError(
                    "Money counts minor units or keeps a scale: give minor_units=True, "
                    "or both precision and scale"
                )
            spec = (
                self.money(currency=currency, minor_units=True)
                if minor_units
                else self.money(
                    precision=cast("int", precision), scale=cast("int", scale), currency=currency
                )
            )
        elif name == "float":
            spec = self.float()
        elif name == "double":
            spec = self.double()
        else:
            spec = NumberSpec(prop.number())
        if range is not None:
            spec = spec.range(**range.given())
        if multiple_of is not None:
            spec = spec.multiple_of(multiple_of)
        return spec if description is None else spec.description(description)

    def integer(self, *, bits: int | None = None, unsigned: bool | None = None) -> NumberSpec[int]:
        return NumberSpec(prop.number.integer(bits=bits, unsigned=unsigned))

    def decimal(self, *, precision: int, scale: int) -> NumberSpec[Float]:
        return NumberSpec(prop.number.decimal(precision=precision, scale=scale))

    def float(self) -> NumberSpec[Float]:
        return NumberSpec(prop.number.float())

    def double(self) -> NumberSpec[Float]:
        return NumberSpec(prop.number.double())

    def int8(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.int8())

    def int16(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.int16())

    def int32(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.int32())

    def int64(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.int64())

    def uint8(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.uint8())

    def uint16(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.uint16())

    def uint32(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.uint32())

    def uint64(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.uint64())

    def positive_integer(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.positive_integer())

    def non_negative_integer(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.non_negative_integer())

    def negative_integer(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.negative_integer())

    def non_positive_integer(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.non_positive_integer())

    def port(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.port())

    def http_status(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.http_status())

    def counter(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.counter())

    def year(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.year())

    def month(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.month())

    def day(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.day())

    def hour(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.hour())

    def minute(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.minute())

    def second(self) -> NumberSpec[int]:
        return NumberSpec(prop.number.second())

    def float32(self) -> NumberSpec[Float]:
        return NumberSpec(prop.number.float32())

    def float64(self) -> NumberSpec[Float]:
        return NumberSpec(prop.number.float64())

    def positive(self) -> NumberSpec[Float]:
        return NumberSpec(prop.number.positive())

    def negative(self) -> NumberSpec[Float]:
        return NumberSpec(prop.number.negative())

    def ratio(self) -> NumberSpec[Float]:
        return NumberSpec(prop.number.ratio())

    def non_negative(self) -> NumberSpec[Float]:
        return NumberSpec(prop.number.non_negative())

    def non_positive(self) -> NumberSpec[Float]:
        return NumberSpec(prop.number.non_positive())

    def percentage(self) -> NumberSpec[Float]:
        return NumberSpec(prop.number.percentage())

    def probability(self) -> NumberSpec[Float]:
        return NumberSpec(prop.number.probability())

    def latitude(self) -> NumberSpec[Float]:
        return NumberSpec(prop.number.latitude())

    def longitude(self) -> NumberSpec[Float]:
        return NumberSpec(prop.number.longitude())

    def quantity(self) -> NumberSpec[Float]:
        return NumberSpec(prop.number.quantity())

    @overload
    def money(
        self,
        *,
        minor_units: Literal[True],
        currency: str | None = None,
    ) -> NumberSpec[int]: ...

    @overload
    def money(
        self,
        *,
        precision: int,
        scale: int,
        currency: str | None = None,
        minor_units: Literal[False] = False,
    ) -> NumberSpec[Float]: ...

    def money(
        self,
        *,
        currency: str | None = None,
        minor_units: bool = False,
        precision: int | None = None,
        scale: int | None = None,
    ) -> NumberSpec[int] | NumberSpec[Float]:
        raw = prop.number.money(
            currency=currency, minor_units=minor_units, precision=precision, scale=scale
        )
        return NumberSpec[int](raw) if minor_units else NumberSpec[Float](raw)

    def rating(self, *, min: int | Float = 0, max: int | Float = 5) -> NumberSpec[Float]:
        return NumberSpec(prop.number.rating(min=min, max=max))

    def score(self, *, min: int | Float = 0, max: int | Float = 100) -> NumberSpec[Float]:
        return NumberSpec(prop.number.score(min=min, max=max))
