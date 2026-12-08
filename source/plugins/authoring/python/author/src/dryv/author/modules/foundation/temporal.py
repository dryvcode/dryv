"""Typed temporal authoring contracts and construction."""

from __future__ import annotations

from typing import (
    TYPE_CHECKING,
)

from dryv.author.modules.foundation.properties import (
    TemporalProperty,
)
from dryv.author.modules.foundation.values import PropertySpec

if TYPE_CHECKING:
    from dryv.author.modules.foundation.property import Property


class TemporalFactory:
    def date(self) -> PropertySpec[str]:
        return PropertySpec(TemporalProperty("date"))

    def time(self) -> PropertySpec[str]:
        return PropertySpec(TemporalProperty("time"))

    def datetime(self) -> PropertySpec[str]:
        return PropertySpec(TemporalProperty("date-time"))

    def instant(self) -> PropertySpec[str]:
        return PropertySpec(TemporalProperty("instant"))

    def zoned(self) -> PropertySpec[str]:
        return PropertySpec(TemporalProperty("zoned-date-time"))

    def duration(self) -> PropertySpec[str]:
        return PropertySpec(TemporalProperty("duration"))

    def yearmonth(self) -> PropertySpec[str]:
        return PropertySpec(TemporalProperty("year-month"))

    def monthday(self) -> PropertySpec[str]:
        return PropertySpec(TemporalProperty("month-day"))

    def interval(self, point: Property[str]) -> PropertySpec[str]:
        return PropertySpec(TemporalProperty("interval", point=point.ref))
