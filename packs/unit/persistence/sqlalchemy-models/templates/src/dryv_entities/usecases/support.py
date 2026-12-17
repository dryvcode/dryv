"""Building blocks the generated use cases combine into one typed query.

They know nothing about a contract: each call is written out per operation, column by column.
"""

from __future__ import annotations

import base64
import json
from datetime import date, datetime
from decimal import Decimal
from collections.abc import Mapping, Sequence
from typing import Literal, Protocol, cast
from uuid import UUID

from sqlalchemy import ColumnElement, and_, false, not_, or_
from sqlalchemy.orm import InstrumentedAttribute

Scalar = str | int | float | bool
Condition = ColumnElement[bool]
Comparison = Literal["=", "<>", "<", "<=", ">", ">="]
TextMatch = Literal["contains", "starts-with", "ends-with"]


class UseCaseError(Exception):
    """A refusal the caller should see: `status` is the HTTP status to answer with."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class Caller(Protocol):
    """Who is calling: the values the operation's policies produced, by policy and name."""

    @property
    def trusted(self) -> Mapping[str, Mapping[str, Scalar]]: ...


def trusted(caller: Caller, policy: str, name: str) -> Scalar:
    """A value a policy produced, or a refusal when the caller has none (never a silent default)."""
    value = caller.trusted.get(policy, {}).get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        raise UseCaseError(403, "FORBIDDEN", "Forbidden")
    return value


def typed(column: InstrumentedAttribute[object], value: object) -> object:
    """A text value (a cursor, a policy value) in the column's Python type."""
    try:
        kind = column.type.python_type
    except NotImplementedError:
        return value
    if not isinstance(value, str):
        return value
    try:
        if kind is UUID:
            return UUID(value)
        if kind is datetime:
            return datetime.fromisoformat(value)
        if kind is date:
            return date.fromisoformat(value)
        if kind is Decimal:
            return Decimal(value)
    except ValueError:
        raise UseCaseError(400, "BAD_REQUEST", "Invalid value.") from None
    return value


def compare(column: InstrumentedAttribute[object], operator: Comparison, value: object) -> Condition | None:
    if value is None:
        return None
    value = typed(column, value)
    if operator == "=":
        return column == value
    if operator == "<>":
        return column != value
    if operator == "<":
        return column < value
    if operator == "<=":
        return column <= value
    if operator == ">":
        return column > value
    return column >= value


def membership(column: InstrumentedAttribute[object], negated: bool, value: Sequence[object] | None) -> Condition | None:
    """`in` (or `not in`) over a list; nothing is in an empty list and everything is outside it."""
    if value is None:
        return None
    if not value:
        return None if negated else false()
    chosen = [typed(column, item) for item in value]
    return column.not_in(chosen) if negated else column.in_(chosen)


def text_match(column: InstrumentedAttribute[object], kind: TextMatch, value: str | None) -> Condition | None:
    if value is None:
        return None
    if kind == "contains":
        return column.contains(value, autoescape=True)
    if kind == "starts-with":
        return column.startswith(value, autoescape=True)
    return column.endswith(value, autoescape=True)


def emptiness(column: InstrumentedAttribute[object], is_null: bool) -> Condition:
    return column.is_(None) if is_null else column.is_not(None)


def all_of(items: Sequence[Condition | None]) -> Condition | None:
    present = [item for item in items if item is not None]
    return and_(*present) if present else None


def any_of(items: Sequence[Condition | None]) -> Condition | None:
    present = [item for item in items if item is not None]
    return or_(*present) if present else None


def negate(item: Condition | None) -> Condition | None:
    return None if item is None else not_(item)


def bounded(value: int | None, fallback: int | None, least: int, most: int, name: str) -> int:
    """A caller's size or page, kept inside what the read allows."""
    chosen = fallback if value is None else value
    if chosen is None:
        raise UseCaseError(400, "BAD_REQUEST", f"{name} is required")
    return min(max(int(chosen), least), most)


def keyset_after(
    orders: Sequence[tuple[InstrumentedAttribute[object], Literal["asc", "desc"]]],
    cursor: Sequence[object],
) -> Condition:
    """The rows after the cursor in the read's final order."""
    if len(cursor) != len(orders):
        raise UseCaseError(400, "BAD_REQUEST", "Invalid cursor.")
    branches: list[Condition] = []
    for index, (column, direction) in enumerate(orders):
        parts: list[Condition] = [
            orders[earlier][0] == typed(orders[earlier][0], cursor[earlier]) for earlier in range(index)
        ]
        value = typed(column, cursor[index])
        parts.append(column > value if direction == "asc" else column < value)
        branches.append(and_(*parts))
    return or_(*branches)


def encode_cursor(values: Sequence[object]) -> str:
    text = json.dumps(values, default=str)
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")


def decode_cursor(text: str | None) -> list[object] | None:
    if not text:
        return None
    try:
        parsed: object = json.loads(base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)))
    except ValueError:
        parsed = None
    if isinstance(parsed, list):
        return [item for item in cast(list[object], parsed)]
    raise UseCaseError(400, "BAD_REQUEST", "Invalid cursor.")
