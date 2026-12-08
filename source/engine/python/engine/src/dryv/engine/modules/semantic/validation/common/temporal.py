from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from dryv.engine.contracts.semantic import (
    CanonicalValue,
    DryvIR,
    TemporalDuration,
    TemporalProperty,
)
from dryv.engine.contracts.semantic.foundation.refs import ExpressionRef
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .expressions import evaluate_expression, infer_expression
from .refs import _child, _error, _registry_name
from .temporal_support import (
    _INTERVAL_POINT_KINDS,
    _apply_duration,
    _compare_temporal,
    _context_now,
    _duration_matches,
    _duration_units_valid,
    _elapsed_seconds,
    _parse_fixed_duration_seconds,
    _parse_temporal_native,
    _TemporalNative,
    _timezone,
)


def _duration_seconds(value: object) -> Decimal:
    if isinstance(value, str):
        return _parse_fixed_duration_seconds(value)
    if not isinstance(value, TemporalDuration):
        raise ValueError("duration range expression must resolve to a duration")
    if value.years is not None or value.months is not None:
        raise ValueError(
            "duration range comparison does not allow years or months because their "
            "length is calendar-dependent"
        )
    return (
        Decimal(value.days or 0) * Decimal(86400)
        + Decimal(value.hours or 0) * Decimal(3600)
        + Decimal(value.minutes or 0) * Decimal(60)
        + Decimal(value.seconds or 0)
        + Decimal(value.milliseconds or 0) / Decimal(1000)
    )


def _resolve_temporal_value(
    ir: DryvIR,
    value: object,
    prop: TemporalProperty,
    now: datetime,
) -> _TemporalNative | TemporalDuration | str:
    raw = getattr(value, "root", value)
    if isinstance(raw, str):
        if prop.kind in {"duration", "interval"}:
            return raw
        return _parse_temporal_native(raw, prop)
    if not isinstance(raw, ExpressionRef):
        raise ValueError("temporal bound must be an absolute value or expression reference")

    result = infer_expression(ir, raw)
    if prop.kind in {"duration", "interval"}:
        if result.kind != "duration":
            raise ValueError(
                f"temporal kind {prop.kind!r} requires a duration expression for range bounds"
            )
    elif result.kind != "temporal" or result.temporal_kind != prop.kind:
        raise ValueError(
            "temporal bound expression must resolve to "
            f"{prop.kind!r}, not {result.temporal_kind or result.kind!r}"
        )

    evaluated = evaluate_expression(ir, raw, now=now)
    if prop.kind in {"duration", "interval"}:
        if not isinstance(evaluated, TemporalDuration):
            raise ValueError("temporal range expression did not evaluate to a duration")
        return evaluated
    if prop.kind == "date":
        if not isinstance(evaluated, date) or isinstance(evaluated, datetime):
            raise ValueError("date bound expression did not evaluate to a date")
        return evaluated
    if prop.kind == "year-month":
        if not isinstance(evaluated, date) or isinstance(evaluated, datetime):
            raise ValueError("year-month bound expression did not evaluate to a year-month")
        return evaluated
    if prop.kind == "time":
        from datetime import time

        if not isinstance(evaluated, time):
            raise ValueError("time bound expression did not evaluate to a time")
        return evaluated
    if not isinstance(evaluated, datetime):
        raise ValueError(f"{prop.kind} bound expression did not evaluate to a date-time")
    if prop.kind == "date-time" and evaluated.tzinfo is not None:
        raise ValueError("date-time bound expression must evaluate to a local date-time")
    if prop.kind in {"instant", "zoned-date-time"} and evaluated.tzinfo is None:
        raise ValueError(f"{prop.kind} bound expression must evaluate to an aware date-time")
    return evaluated


def _duration_range_bounds(
    ir: DryvIR,
    prop: TemporalProperty,
    now: datetime,
) -> tuple[Decimal | None, Decimal | None]:
    if prop.range is None:
        return None, None
    minimum = None
    maximum = None
    if prop.range.min is not None:
        minimum = _duration_seconds(_resolve_temporal_value(ir, prop.range.min, prop, now))
    if prop.range.max is not None:
        maximum = _duration_seconds(_resolve_temporal_value(ir, prop.range.max, prop, now))
    if minimum is not None and maximum is not None and minimum > maximum:
        raise ValueError("temporal range min must not exceed max")
    return minimum, maximum


def _duration_in_range(
    ir: DryvIR,
    prop: TemporalProperty,
    value: object,
    now: datetime,
) -> bool:
    try:
        actual = _parse_fixed_duration_seconds(value)
        minimum, maximum = _duration_range_bounds(ir, prop, now)
    except ValueError:
        return False
    if minimum is not None and actual < minimum:
        return False
    return not (maximum is not None and actual > maximum)


def _validate_temporal_property(
    ir: DryvIR,
    name: str,
    prop: TemporalProperty,
) -> list[RuntimeIRDiagnostic]:
    path = _child("#/properties/temporal", name)
    diagnostics: list[RuntimeIRDiagnostic] = []

    if prop.time_zone is not None:
        try:
            _timezone(prop.time_zone)
        except ValueError as exc:
            diagnostics.append(
                _error("ir.temporal.invalid_time_zone", str(exc), _child(path, "time_zone"))
            )

    if prop.kind == "interval":
        assert prop.point is not None
        point_name = _registry_name(prop.point.ref, "properties/temporal")
        point = None if point_name is None else ir.properties.temporal.get(point_name)
        if point is None:
            diagnostics.append(
                _error(
                    "ir.temporal.unresolved_point",
                    f"interval point reference {prop.point.ref!r} does not resolve",
                    _child(path, "point"),
                )
            )
        elif point.kind not in _INTERVAL_POINT_KINDS:
            diagnostics.append(
                _error(
                    "ir.temporal.invalid_point",
                    "interval point must reference date, time, date-time, instant, or "
                    "zoned-date-time",
                    _child(path, "point"),
                )
            )

    if prop.kind in {"time", "duration", "interval", "month-day"} and (
        prop.past is not None or prop.future is not None
    ):
        diagnostics.append(
            _error(
                "ir.temporal.invalid_direction",
                f"temporal kind {prop.kind!r} cannot use past/future constraints",
                path,
            )
        )

    for direction_name in ("past", "future"):
        rule = getattr(prop, direction_name)
        if isinstance(rule, TemporalDuration) and not _duration_units_valid(rule, prop):
            diagnostics.append(
                _error(
                    "ir.temporal.invalid_direction",
                    f"temporal kind {prop.kind!r} does not support one or more "
                    f"{direction_name} duration units",
                    _child(path, direction_name),
                )
            )

    if prop.range is not None:
        now = datetime.now(UTC)
        if prop.kind in {"duration", "interval"}:
            try:
                _duration_range_bounds(ir, prop, now)
            except (ValueError, OverflowError) as exc:
                diagnostics.append(
                    _error("ir.temporal.invalid_range", str(exc), _child(path, "range"))
                )
        else:
            resolved: dict[str, _TemporalNative] = {}
            for bound_name in ("min", "max"):
                bound = getattr(prop.range, bound_name)
                if bound is None:
                    continue
                try:
                    resolved_value = _resolve_temporal_value(ir, bound, prop, now)
                    if isinstance(resolved_value, (TemporalDuration, str)):
                        raise ValueError("point temporal range cannot resolve to duration")
                    resolved[bound_name] = resolved_value
                except (ValueError, OverflowError) as exc:
                    diagnostics.append(
                        _error(
                            "ir.temporal.invalid_range",
                            str(exc),
                            _child(path, "range", bound_name),
                        )
                    )
            if "min" in resolved and "max" in resolved:
                try:
                    invalid_order = _compare_temporal(resolved["min"], resolved["max"], "gt")
                except ValueError as exc:
                    diagnostics.append(
                        _error("ir.temporal.invalid_range", str(exc), _child(path, "range"))
                    )
                else:
                    if invalid_order:
                        diagnostics.append(
                            _error(
                                "ir.temporal.invalid_range",
                                "temporal range min must not exceed max",
                                _child(path, "range"),
                            )
                        )
    return diagnostics


def _interval_matches(ir: DryvIR, prop: TemporalProperty, native: object, now: datetime) -> bool:
    if not isinstance(native, dict) or set(native) != {"start", "end"} or prop.point is None:
        return False
    point_name = _registry_name(prop.point.ref, "properties/temporal")
    point = None if point_name is None else ir.properties.temporal.get(point_name)
    if point is None or point.kind not in _INTERVAL_POINT_KINDS:
        return False
    start = native["start"]
    end = native["end"]
    if not isinstance(start, CanonicalValue):
        start = CanonicalValue.model_validate(start)
    if not isinstance(end, CanonicalValue):
        end = CanonicalValue.model_validate(end)
    if not _temporal_matches(ir, point, start, now) or not _temporal_matches(ir, point, end, now):
        return False
    if not isinstance(start.root, str) or not isinstance(end.root, str):
        return False
    try:
        left = _parse_temporal_native(start.root, point)
        right = _parse_temporal_native(end.root, point)
        if _compare_temporal(left, right, "gt"):
            return False
        if prop.range is not None:
            elapsed = _elapsed_seconds(left, right)
            minimum, maximum = _duration_range_bounds(ir, prop, now)
            if minimum is not None and elapsed < minimum:
                return False
            if maximum is not None and elapsed > maximum:
                return False
        return True
    except (TypeError, ValueError):
        return False


def _temporal_matches(
    ir: DryvIR,
    prop: TemporalProperty,
    value: CanonicalValue,
    now: datetime | None = None,
) -> bool:
    stable_now = datetime.now(UTC) if now is None else now
    native = value.root
    if prop.kind == "duration":
        if not _duration_matches(native):
            return False
        return prop.range is None or _duration_in_range(ir, prop, native, stable_now)
    if prop.kind == "interval":
        return _interval_matches(ir, prop, native, stable_now)
    if not isinstance(native, str):
        return False
    try:
        parsed = _parse_temporal_native(native, prop)
    except ValueError:
        return False
    if prop.range is None and prop.past is None and prop.future is None:
        return True
    if prop.kind in {"time", "month-day"}:
        comparable_now: _TemporalNative | None = None
    elif prop.kind == "date":
        comparable_now = _context_now(stable_now, prop.time_zone).date()
    elif prop.kind == "year-month":
        current = _context_now(stable_now, prop.time_zone)
        comparable_now = date(current.year, current.month, 1)
    elif prop.kind == "date-time":
        comparable_now = _context_now(stable_now, prop.time_zone).replace(tzinfo=None)
    else:
        comparable_now = _context_now(stable_now, prop.time_zone)
    try:
        if prop.range is not None:
            if prop.range.min is not None:
                minimum = _resolve_temporal_value(ir, prop.range.min, prop, stable_now)
                if isinstance(minimum, (TemporalDuration, str)) or _compare_temporal(
                    parsed, minimum, "lt"
                ):
                    return False
            if prop.range.max is not None:
                maximum = _resolve_temporal_value(ir, prop.range.max, prop, stable_now)
                if isinstance(maximum, (TemporalDuration, str)) or _compare_temporal(
                    parsed, maximum, "gt"
                ):
                    return False
        if prop.past is not None:
            if comparable_now is None or _compare_temporal(parsed, comparable_now, "ge"):
                return False
            if isinstance(prop.past, TemporalDuration):
                assert isinstance(comparable_now, (date, datetime))
                minimum = _apply_duration(comparable_now, prop.past, -1)
                if _compare_temporal(parsed, minimum, "lt"):
                    return False
        if prop.future is not None:
            if comparable_now is None or _compare_temporal(parsed, comparable_now, "le"):
                return False
            if isinstance(prop.future, TemporalDuration):
                assert isinstance(comparable_now, (date, datetime))
                maximum = _apply_duration(comparable_now, prop.future, 1)
                if _compare_temporal(parsed, maximum, "gt"):
                    return False
    except (TypeError, ValueError, OverflowError):
        return False
    return True
