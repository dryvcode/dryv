"""Typed temporal authoring contracts and construction."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import (
    TYPE_CHECKING,
    Literal,
)

from dryv.author.contracts import TemporalDurationState
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.foundation.kind import TemporalKind
from dryv.author.modules.foundation.properties import (
    TemporalProperty,
)
from dryv.author.modules.foundation.values import TemporalSpec

if TYPE_CHECKING:
    from dryv.author.modules.behavior.handles import Calculation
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


_POINTS = {"time", "datetime", "instant", "zoned"}


class TemporalFactory:
    offset = TemporalOffset

    def __call__(
        self,
        *,
        kind: TemporalKind | type[TemporalKind],
        precision: Literal["second", "millisecond", "microsecond"] | None = None,
        past: Literal[True] | TemporalOffset | None = None,
        future: Literal[True] | TemporalOffset | None = None,
        min: str | Calculation[str] | None = None,
        max: str | Calculation[str] | None = None,
        zone: str | None = None,
        description: str | None = None,
    ) -> TemporalSpec:
        """One temporal value in one call: `Property.temporal(kind=kind.Instant, precision="millisecond")`.

        Only the options of the chosen kind are accepted: a calendar date has no precision, a
        duration has no past or future, and a zone belongs to a zoned value.
        """
        if not (
            isinstance(kind, TemporalKind)
            or (isinstance(kind, type) and issubclass(kind, TemporalKind))
        ):
            raise AuthoringError(
                f"Property.temporal takes a temporal kind such as kind.Instant, not {kind!r}"
            )
        name = kind.factory
        if precision is not None and name not in _POINTS:
            raise AuthoringError(
                f"precision does not apply to {name}; it describes a point in time"
            )
        if zone is not None and name not in {"zoned", "datetime"}:
            raise AuthoringError(f"zone does not apply to {name}; use a zoned date-time")
        if name == "duration" and any(item is not None for item in (past, future, min, max)):
            raise AuthoringError(
                "A duration measures elapsed time; it has no past, future or bounds"
            )
        if past is not None and future is not None:
            raise AuthoringError("A value cannot be required in both the past and the future")
        spec: TemporalSpec = getattr(self, name)()
        if precision is not None:
            spec = spec.precision(precision)
        if past is not None:
            spec = spec.past(past)
        if future is not None:
            spec = spec.future(future)
        if min is not None or max is not None:
            spec = spec.between(min=min, max=max)
        if zone is not None:
            spec = spec.zone(zone)
        return spec if description is None else spec.description(description)

    def date(self) -> TemporalSpec:
        return TemporalSpec(TemporalProperty("date"))

    def time(self) -> TemporalSpec:
        return TemporalSpec(TemporalProperty("time"))

    def datetime(self) -> TemporalSpec:
        return TemporalSpec(TemporalProperty("date-time"))

    def instant(self) -> TemporalSpec:
        return TemporalSpec(TemporalProperty("instant"))

    def zoned(self) -> TemporalSpec:
        return TemporalSpec(TemporalProperty("zoned-date-time"))

    def duration(self) -> TemporalSpec:
        return TemporalSpec(TemporalProperty("duration"))

    def yearmonth(self) -> TemporalSpec:
        return TemporalSpec(TemporalProperty("year-month"))

    def monthday(self) -> TemporalSpec:
        return TemporalSpec(TemporalProperty("month-day"))

    def interval(self, point: Property[str]) -> TemporalSpec:
        return TemporalSpec(TemporalProperty("interval", point=point.ref))
