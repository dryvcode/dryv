"""Typed number authoring contracts and construction."""

from __future__ import annotations

from builtins import float as Float
from typing import Literal, overload

from dryv.author.modules.foundation.properties import prop
from dryv.author.modules.foundation.values import PropertySpec


class NumberFactory:
    def __call__(self) -> PropertySpec[Float]:
        return PropertySpec(prop.number())

    def integer(
        self, *, bits: int | None = None, unsigned: bool | None = None
    ) -> PropertySpec[int]:
        return PropertySpec(prop.number.integer(bits=bits, unsigned=unsigned))

    def decimal(self, *, precision: int, scale: int) -> PropertySpec[Float]:
        return PropertySpec(prop.number.decimal(precision=precision, scale=scale))

    def float(self) -> PropertySpec[Float]:
        return PropertySpec(prop.number.float())

    def double(self) -> PropertySpec[Float]:
        return PropertySpec(prop.number.double())

    def int8(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.int8())

    def int16(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.int16())

    def int32(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.int32())

    def int64(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.int64())

    def uint8(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.uint8())

    def uint16(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.uint16())

    def uint32(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.uint32())

    def uint64(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.uint64())

    def positive_integer(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.positive_integer())

    def non_negative_integer(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.non_negative_integer())

    def negative_integer(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.negative_integer())

    def non_positive_integer(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.non_positive_integer())

    def port(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.port())

    def http_status(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.http_status())

    def counter(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.counter())

    def year(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.year())

    def month(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.month())

    def day(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.day())

    def hour(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.hour())

    def minute(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.minute())

    def second(self) -> PropertySpec[int]:
        return PropertySpec(prop.number.second())

    def float32(self) -> PropertySpec[Float]:
        return PropertySpec(prop.number.float32())

    def float64(self) -> PropertySpec[Float]:
        return PropertySpec(prop.number.float64())

    def positive(self) -> PropertySpec[Float]:
        return PropertySpec(prop.number.positive())

    def negative(self) -> PropertySpec[Float]:
        return PropertySpec(prop.number.negative())

    def ratio(self) -> PropertySpec[Float]:
        return PropertySpec(prop.number.ratio())

    def non_negative(self) -> PropertySpec[Float]:
        return PropertySpec(prop.number.non_negative())

    def non_positive(self) -> PropertySpec[Float]:
        return PropertySpec(prop.number.non_positive())

    def percentage(self) -> PropertySpec[Float]:
        return PropertySpec(prop.number.percentage())

    def probability(self) -> PropertySpec[Float]:
        return PropertySpec(prop.number.probability())

    def latitude(self) -> PropertySpec[Float]:
        return PropertySpec(prop.number.latitude())

    def longitude(self) -> PropertySpec[Float]:
        return PropertySpec(prop.number.longitude())

    def quantity(self) -> PropertySpec[Float]:
        return PropertySpec(prop.number.quantity())

    @overload
    def money(
        self,
        *,
        minor_units: Literal[True],
        currency: str | None = None,
    ) -> PropertySpec[int]: ...

    @overload
    def money(
        self,
        *,
        precision: int,
        scale: int,
        currency: str | None = None,
        minor_units: Literal[False] = False,
    ) -> PropertySpec[Float]: ...

    def money(
        self,
        *,
        currency: str | None = None,
        minor_units: bool = False,
        precision: int | None = None,
        scale: int | None = None,
    ) -> PropertySpec[int] | PropertySpec[Float]:
        raw = prop.number.money(
            currency=currency, minor_units=minor_units, precision=precision, scale=scale
        )
        return PropertySpec[int](raw) if minor_units else PropertySpec[Float](raw)

    def rating(self, *, min: int | Float = 0, max: int | Float = 5) -> PropertySpec[Float]:
        return PropertySpec(prop.number.rating(min=min, max=max))

    def score(self, *, min: int | Float = 0, max: int | Float = 100) -> PropertySpec[Float]:
        return PropertySpec(prop.number.score(min=min, max=max))
