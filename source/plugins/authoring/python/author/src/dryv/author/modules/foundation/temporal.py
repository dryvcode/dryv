"""Typed temporal authoring contracts and construction."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import (
    TYPE_CHECKING,
)

from dryv.author.contracts import TemporalDurationState
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.foundation.properties import (
    TemporalProperty,
)
from dryv.author.modules.foundation.values import PropertySpec

if TYPE_CHECKING:
    from dryv.author.modules.foundation.property import Property


@dataclass(frozen=True, kw_only=True)
class TemporalOffset:
    """Authored relative temporal bound; not an application duration value."""

    years: int | None = None
    months: int | None = None
    days: int | None = None
    hours: int | None = None
    minutes: int | None = None
    seconds: int | float | None = None
    milliseconds: int | None = None

    def __post_init__(self) -> None:
        parts = (
            self.years,
            self.months,
            self.days,
            self.hours,
            self.minutes,
            self.seconds,
            self.milliseconds,
        )
        if all(value is None for value in parts):
            raise AuthoringError("Temporal offsets require at least one component")
        for integer_part in (
            self.years,
            self.months,
            self.days,
            self.hours,
            self.minutes,
            self.milliseconds,
        ):
            if integer_part is not None and (
                isinstance(integer_part, bool) or not isinstance(integer_part, int)
            ):
                raise AuthoringError("Temporal calendar components require integers")
        for value in parts:
            if value is not None and (isinstance(value, bool) or value < 0 or not isfinite(value)):
                raise AuthoringError(
                    "Temporal offset components must be finite nonnegative numbers"
                )


def offset_state(value: TemporalOffset) -> TemporalDurationState:
    if not isinstance(value, TemporalOffset):
        raise AuthoringError("Temporal direction requires True or an authored temporal offset")
    return TemporalDurationState(
        years=value.years,
        months=value.months,
        days=value.days,
        hours=value.hours,
        minutes=value.minutes,
        seconds=value.seconds,
        milliseconds=value.milliseconds,
    )


class TemporalFactory:
    offset = TemporalOffset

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
