from __future__ import annotations

import calendar
import re
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Literal, TypeAlias
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dryv.engine.contracts.semantic import TemporalDuration, TemporalProperty

_TemporalNative: TypeAlias = date | datetime | time | tuple[int, int]
_TemporalOrder: TypeAlias = Literal["lt", "le", "gt", "ge"]
_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_PATTERN = re.compile(r"^\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?$")
_LOCAL_DATE_TIME_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?$")
_INSTANT_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?P<fraction>\.\d{1,6})?Z$")
_ZONED_DATE_TIME_PATTERN = re.compile(
    r"^(?P<local>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?P<fraction>\.\d{1,6})?)"
    r"(?P<offset>Z|[+-]\d{2}:\d{2})"
    r"\[(?P<zone>[A-Za-z0-9._+-]+(?:/[A-Za-z0-9._+-]+)*)\]$"
)
_YEAR_MONTH_PATTERN = re.compile(r"^(?P<year>\d{4})-(?P<month>\d{2})$")
_MONTH_DAY_PATTERN = re.compile(r"^--(?P<month>\d{2})-(?P<day>\d{2})$")
_DURATION_PATTERN = re.compile(
    r"^P(?=\d|T\d)(?:(?P<years>\d+)Y)?(?:(?P<months>\d+)M)?(?:(?P<days>\d+)D)?"
    r"(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+(?:\.\d+)?)S)?)?$"
)
_INTERVAL_POINT_KINDS = frozenset({"date", "time", "date-time", "instant", "zoned-date-time"})


def _timezone(name: str | None) -> ZoneInfo:
    if name is None:
        return ZoneInfo("UTC")
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"unknown IANA timezone {name!r}") from exc


def _context_now(now: datetime, time_zone: str | None) -> datetime:
    return now.astimezone(_timezone(time_zone))


def _fraction_digits(value: str) -> int:
    if "." not in value:
        return 0
    fraction = value.split(".", 1)[1]
    for marker in ("Z", "+", "-"):
        if marker in fraction:
            fraction = fraction.split(marker, 1)[0]
    return len(fraction)


def _precision_digits(prop: TemporalProperty) -> int | None:
    if prop.precision is None:
        return None
    return {"second": 0, "millisecond": 3, "microsecond": 6}[prop.precision]


def _temporal_key(value: _TemporalNative) -> tuple[str, tuple[int, ...]]:
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            normalized = value.astimezone(UTC)
            return (
                "instant",
                (
                    normalized.year,
                    normalized.month,
                    normalized.day,
                    normalized.hour,
                    normalized.minute,
                    normalized.second,
                    normalized.microsecond,
                ),
            )
        return (
            "date-time",
            (
                value.year,
                value.month,
                value.day,
                value.hour,
                value.minute,
                value.second,
                value.microsecond,
            ),
        )
    if isinstance(value, time):
        return "time", (value.hour, value.minute, value.second, value.microsecond)
    if isinstance(value, tuple):
        return "month-day", value
    return "date", (value.year, value.month, value.day)


def _compare_temporal(
    left: _TemporalNative,
    right: _TemporalNative,
    operation: _TemporalOrder,
) -> bool:
    left_kind, left_key = _temporal_key(left)
    right_kind, right_key = _temporal_key(right)
    if left_kind != right_kind:
        raise ValueError("temporal values must use the same comparable kind")
    if operation == "lt":
        return left_key < right_key
    if operation == "le":
        return left_key <= right_key
    if operation == "gt":
        return left_key > right_key
    return left_key >= right_key


def _shift_months(value: date | datetime, months: int) -> date | datetime:
    month_index = value.year * 12 + (value.month - 1) + months
    year, month_zero = divmod(month_index, 12)
    month = month_zero + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


def _apply_duration(
    value: date | datetime,
    duration: TemporalDuration,
    direction: int,
) -> date | datetime:
    years = (duration.years or 0) * direction
    months = (duration.months or 0) * direction
    shifted = _shift_months(value, years * 12 + months)
    delta = timedelta(
        days=(duration.days or 0) * direction,
        hours=(duration.hours or 0) * direction,
        minutes=(duration.minutes or 0) * direction,
        seconds=(duration.seconds or 0) * direction,
        milliseconds=(duration.milliseconds or 0) * direction,
    )
    return shifted + delta


def _parse_zoned_date_time(value: str, prop: TemporalProperty) -> datetime:
    match = _ZONED_DATE_TIME_PATTERN.fullmatch(value)
    if match is None:
        raise ValueError(
            "zoned-date-time values must use YYYY-MM-DDTHH:MM:SS+HH:MM[Area/Location] form"
        )
    expected_digits = _precision_digits(prop)
    if expected_digits is not None and _fraction_digits(match.group("local")) != expected_digits:
        raise ValueError(f"zoned-date-time value does not match {prop.precision} precision")
    local_text = match.group("local")
    offset_text = match.group("offset")
    zone_name = match.group("zone")
    zone = _timezone(zone_name)
    offset_value = "+00:00" if offset_text == "Z" else offset_text
    aware = datetime.fromisoformat(f"{local_text}{offset_value}")
    local = datetime.fromisoformat(local_text)
    in_zone = aware.astimezone(zone)
    if in_zone.replace(tzinfo=None) != local:
        raise ValueError(f"zoned-date-time offset does not match IANA timezone {zone_name!r}")
    return in_zone


def _parse_temporal_native(value: str, prop: TemporalProperty) -> _TemporalNative:
    if prop.kind == "date":
        if _DATE_PATTERN.fullmatch(value) is None:
            raise ValueError("date values must use YYYY-MM-DD")
        return date.fromisoformat(value)
    if prop.kind == "time":
        if _TIME_PATTERN.fullmatch(value) is None:
            raise ValueError("time values must use HH:MM:SS with optional fractional seconds")
        return time.fromisoformat(value)
    if prop.kind == "date-time":
        if _LOCAL_DATE_TIME_PATTERN.fullmatch(value) is None:
            raise ValueError("date-time values must use local YYYY-MM-DDTHH:MM:SS form")
        return datetime.fromisoformat(value)
    if prop.kind == "instant":
        if _INSTANT_PATTERN.fullmatch(value) is None:
            raise ValueError("instant values must use UTC YYYY-MM-DDTHH:MM:SSZ form")
        expected_digits = _precision_digits(prop)
        if expected_digits is not None and _fraction_digits(value) != expected_digits:
            raise ValueError(f"instant value does not match {prop.precision} precision")
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    if prop.kind == "zoned-date-time":
        return _parse_zoned_date_time(value, prop)
    if prop.kind == "year-month":
        match = _YEAR_MONTH_PATTERN.fullmatch(value)
        if match is None:
            raise ValueError("year-month values must use YYYY-MM")
        return date(int(match.group("year")), int(match.group("month")), 1)
    if prop.kind == "month-day":
        match = _MONTH_DAY_PATTERN.fullmatch(value)
        if match is None:
            raise ValueError("month-day values must use --MM-DD")
        month = int(match.group("month"))
        day = int(match.group("day"))
        date(2000, month, day)
        return month, day
    raise ValueError(f"temporal kind {prop.kind!r} is not a scalar point value")


def _parse_fixed_duration_seconds(value: object) -> Decimal:
    if not isinstance(value, str):
        raise ValueError("duration range bounds must be literal ISO 8601 duration strings")
    match = _DURATION_PATTERN.fullmatch(value)
    if match is None:
        raise ValueError("duration values must use normalized ISO 8601 duration form")
    if match.group("years") is not None or match.group("months") is not None:
        raise ValueError(
            "duration range comparison does not allow years or months because their length is calendar-dependent"
        )
    try:
        days = Decimal(match.group("days") or "0")
        hours = Decimal(match.group("hours") or "0")
        minutes = Decimal(match.group("minutes") or "0")
        seconds = Decimal(match.group("seconds") or "0")
    except InvalidOperation as exc:
        raise ValueError("duration contains an invalid numeric component") from exc
    return days * Decimal(86400) + hours * Decimal(3600) + minutes * Decimal(60) + seconds


def _duration_matches(native: object) -> bool:
    return isinstance(native, str) and _DURATION_PATTERN.fullmatch(native) is not None


def _elapsed_seconds(left: _TemporalNative, right: _TemporalNative) -> Decimal:
    if isinstance(left, datetime) and isinstance(right, datetime):
        if left.tzinfo is not None and right.tzinfo is not None:
            delta = right.astimezone(UTC) - left.astimezone(UTC)
        elif left.tzinfo is None and right.tzinfo is None:
            delta = right - left
        else:
            raise ValueError("interval endpoints must use the same temporal kind")
    elif isinstance(left, time) and isinstance(right, time):
        left_delta = timedelta(
            hours=left.hour,
            minutes=left.minute,
            seconds=left.second,
            microseconds=left.microsecond,
        )
        right_delta = timedelta(
            hours=right.hour,
            minutes=right.minute,
            seconds=right.second,
            microseconds=right.microsecond,
        )
        delta = right_delta - left_delta
    elif (
        isinstance(left, date)
        and not isinstance(left, datetime)
        and isinstance(right, date)
        and not isinstance(right, datetime)
    ):
        delta = right - left
    else:
        raise ValueError("interval endpoints must use a comparable point kind")
    return Decimal(delta.days * 86400 + delta.seconds) + (
        Decimal(delta.microseconds) / Decimal(1_000_000)
    )


def _duration_units_valid(duration: TemporalDuration, prop: TemporalProperty) -> bool:
    if prop.kind in {"date", "year-month"}:
        forbidden: tuple[str, ...] = ("hours", "minutes", "seconds", "milliseconds")
        if prop.kind == "year-month":
            forbidden = ("days", *forbidden)
        return all(getattr(duration, name) is None for name in forbidden)
    return prop.kind not in {"time", "duration", "interval", "month-day"}
