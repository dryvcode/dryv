"""Typed number authoring contracts and construction."""

from __future__ import annotations

from builtins import float as Float
from typing import Literal, overload

from dryv.author.modules.foundation.properties import prop
from dryv.author.modules.foundation.values import NumberSpec


class NumberFactory:
    def __call__(self) -> NumberSpec[Float]:
        return NumberSpec(prop.number())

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
