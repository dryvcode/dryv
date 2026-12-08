"""Canonical partition bound and calendar validation independent of SQL rendering."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from dryv.engine.contracts.semantic import BooleanProperty, DryvIR, NumberProperty, StringProperty
from dryv.engine.contracts.semantic.definitions.partitioning import (
    ListPartitionBound,
    PartitionScalar,
    PostgresPartition,
    PostgresPartitioning,
    RangePartitionBound,
)


@dataclass(frozen=True)
class PartitionColumn:
    name: str
    type: str
    nullable: bool = False
    generated: bool = False


def partition_columns(ir: DryvIR, name: str) -> list[PartitionColumn]:
    from dryv.engine.modules.semantic.schemas import effective_fields

    result = []
    for field_name, field in effective_fields(ir, name):
        kind = "unsupported"
        if field.ref is not None and field.array is None:
            prop = ir.properties.primitives.get(field.ref.removeprefix("#/properties/primitives/"))
            if isinstance(prop, StringProperty):
                kind = "uuid" if prop.format == "uuid" else "text"
            elif isinstance(prop, BooleanProperty):
                kind = "boolean"
            elif isinstance(prop, NumberProperty):
                kind = (
                    "bigint"
                    if prop.kind == "integer" and prop.bits == 64
                    else "integer"
                    if prop.kind == "integer"
                    else "double precision"
                    if prop.kind == "double"
                    else "numeric"
                )
            elif field.ref.startswith("#/properties/temporal/"):
                temporal = ir.properties.temporal.get(
                    field.ref.removeprefix("#/properties/temporal/")
                )
                if temporal is not None:
                    kind = {"date": "date", "date-time": "timestamp", "instant": "timestamptz"}.get(
                        temporal.kind, "unsupported"
                    )
            elif field.ref.startswith("#/properties/enums/"):
                enum = ir.properties.enums.get(field.ref.removeprefix("#/properties/enums/"))
                if enum is not None:
                    values = [item.value for item in enum.values.values()]
                    kind = (
                        "boolean"
                        if all(isinstance(value, bool) for value in values)
                        else "integer"
                        if all(
                            isinstance(value, int) and not isinstance(value, bool)
                            for value in values
                        )
                        else "text"
                        if all(isinstance(value, str) for value in values)
                        else "unsupported"
                    )
        result.append(
            PartitionColumn(
                field_name,
                kind,
                bool(field.nullable or field.optional),
                field.generated is not None,
            )
        )
    return result


def _scalar(value: PartitionScalar, column: PartitionColumn) -> PartitionScalar:
    if value is None:
        return None
    try:
        if column.type in {"integer", "bigint", "numeric", "double precision"}:
            if isinstance(value, bool):
                raise ValueError("boolean is not a numeric bound")
            number = Decimal(str(value))
            if not number.is_finite():
                raise ValueError("numeric bounds must be finite")
            if column.type in {"integer", "bigint"}:
                if number != number.to_integral_value():
                    raise ValueError("integer bounds must be integral")
                limit = 2 ** (31 if column.type == "integer" else 63)
                if not -limit <= number < limit:
                    raise ValueError("integer bound exceeds column range")
            if abs(number.adjusted()) > 1024 or len(number.as_tuple().digits) > 1024:
                raise ValueError("numeric partition bounds must fit within 1024 digits")
            rendered = format(number, "f")
            return (
                (rendered.rstrip("0").rstrip(".") if "." in rendered else rendered)
                if number
                else "0"
            )
        if column.type == "boolean":
            if not isinstance(value, bool):
                raise ValueError("boolean partition values must be booleans")
            return value
        if not isinstance(value, str):
            raise ValueError("partition value must be a string for this column")
        if column.type == "uuid":
            return str(UUID(value))
        if column.type == "date":
            return date.fromisoformat(value).isoformat()
        if column.type in {"timestamp", "timestamptz"}:
            point = datetime.fromisoformat(value)
            if (point.tzinfo is not None) != (column.type == "timestamptz"):
                raise ValueError("timestamp bound timezone does not match column type")
            if point.tzinfo is not None:
                point = point.astimezone(UTC)
            return point.isoformat(sep=" ")
        if column.type == "text":
            if "\x00" in value:
                raise ValueError("PostgreSQL text cannot contain NUL")
            return value
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"invalid partition value for {column.name}: {exc}") from exc
    raise ValueError(f"{column.name}: unsupported partition column type {column.type}")


def _calendar_partitions(
    layout: PostgresPartitioning, columns: list[PartitionColumn]
) -> PostgresPartitioning:
    series = layout.series
    if series is None:
        return layout
    from calendar import monthrange
    from datetime import timedelta

    if columns[0].type not in {"date", "timestamp", "timestamptz"}:
        raise ValueError("calendar series require a date or timestamp key")
    point, end = date.fromisoformat(series.start), date.fromisoformat(series.end)
    if point >= end:
        raise ValueError("calendar series start must precede end")
    if series.unit in {"month", "year"} and point.day != 1:
        raise ValueError("month/year series must start on a first day")
    if series.unit == "year" and point.month != 1:
        raise ValueError("year series must start on January 1")
    parts = list(layout.partitions)

    def value(day: date) -> str:
        if columns[0].type == "date":
            return day.isoformat()
        return day.isoformat() + (
            " 00:00:00+00:00" if columns[0].type == "timestamptz" else " 00:00:00"
        )

    while point < end:
        if len(parts) >= 1024:
            raise ValueError("calendar series exceeds 1024 partitions")
        if series.unit == "day":
            following = point + timedelta(days=series.step)
        else:
            offset = (
                point.year * 12
                + point.month
                - 1
                + series.step * (12 if series.unit == "year" else 1)
            )
            year, month = divmod(offset, 12)
            following = date(year, month + 1, min(point.day, monthrange(year, month + 1)[1]))
        if following > end:
            raise ValueError("calendar series end must align with its interval")
        parts.append(
            PostgresPartition(
                name=series.name.format(
                    year=str(point.year).zfill(4),
                    month=str(point.month).zfill(2),
                    day=str(point.day).zfill(2),
                ),
                bound=RangePartitionBound(lower=[value(point)], upper=[value(following)]),
            )
        )
        point = following
    return PostgresPartitioning(strategy=layout.strategy, keys=layout.keys, partitions=parts)


def normalize_partitioning(
    layout: PostgresPartitioning, columns: list[PartitionColumn]
) -> PostgresPartitioning:
    selected = []
    for key in layout.keys:
        column = next((item for item in columns if item.name == key), None)
        if column is None or column.generated:
            raise ValueError(f"partition key {key!r} must be an existing non-generated column")
        if column.type in {"geometry", "jsonb"}:
            raise ValueError(f"unsupported partition key type {column.type}")
        if layout.strategy == "range" and column.type not in {
            "integer",
            "bigint",
            "numeric",
            "double precision",
            "date",
            "timestamp",
            "timestamptz",
        }:
            raise ValueError("range partitioning requires numeric, date or timestamp keys")
        selected.append(column)
    layout = _calendar_partitions(layout, selected)
    partitions = []
    ranges: list[tuple[tuple[tuple[int, Decimal], ...], tuple[tuple[int, Decimal], ...]]] = []
    for item in layout.partitions:
        bound = item.bound
        if isinstance(bound, ListPartitionBound):
            if None in bound.values and not selected[0].nullable:
                raise ValueError("NULL partition routes require a nullable key")
            values = [_scalar(value, selected[0]) for value in bound.values]
            bound = ListPartitionBound(
                values=sorted(values, key=lambda value: (str(type(value)), str(value)))
            )
        elif isinstance(bound, RangePartitionBound):
            lower = [
                _scalar(value, column)
                for value, column in zip(
                    bound.lower or [None] * len(selected), selected, strict=True
                )
            ]
            upper = [
                _scalar(value, column)
                for value, column in zip(
                    bound.upper or [None] * len(selected), selected, strict=True
                )
            ]
            start = tuple(
                (0, Decimal(0)) if value is None else (1, _range_order(str(value), column))
                for value, column in zip(lower, selected, strict=True)
            )
            end = tuple(
                (2, Decimal(0)) if value is None else (1, _range_order(str(value), column))
                for value, column in zip(upper, selected, strict=True)
            )
            if start >= end:
                raise ValueError("range lower bound must precede upper bound")
            if any(old_start < end and start < old_end for old_start, old_end in ranges):
                raise ValueError("range partitions must not overlap")
            ranges.append((start, end))
            bound = RangePartitionBound(lower=lower, upper=upper)
        partitions.append(
            PostgresPartition(
                name=item.name,
                bound=bound,
                partitioning=None
                if item.partitioning is None
                else normalize_partitioning(item.partitioning, columns),
            )
        )
    return PostgresPartitioning(strategy=layout.strategy, keys=layout.keys, partitions=partitions)


def _range_order(value: str, column: PartitionColumn) -> Decimal:
    if column.type == "date":
        return Decimal(date.fromisoformat(value).toordinal())
    if column.type in {"timestamp", "timestamptz"}:
        point = datetime.fromisoformat(value)
        origin = datetime(1970, 1, 1, tzinfo=point.tzinfo)
        delta = point - origin
        return Decimal((delta.days * 86400 + delta.seconds) * 1000000 + delta.microseconds)
    return Decimal(value)


def layout_keys(layout: PostgresPartitioning) -> set[str]:
    return set(layout.keys) | {
        key
        for item in layout.partitions
        if item.partitioning is not None
        for key in layout_keys(item.partitioning)
    }
