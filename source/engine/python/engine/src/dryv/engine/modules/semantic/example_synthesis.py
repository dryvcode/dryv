"""A witness value for a property that has no authored example, from its format and constraints.

One fixed rule set for every project: a format has one literal witness, text is built from a fixed word, a
pattern is read by a small regular-expression walker, numbers start at the lowest allowed value, temporal
kinds use fixed dates. The result is checked against every constraint it was built from; when a constraint
cannot be read or met the answer is `None` (the value stays unset) rather than a guess. Nothing depends on
the clock, the machine or the order of the IR.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from dryv.engine.contracts.semantic.definitions.properties import (
    BooleanProperty,
    NumberProperty,
    StringProperty,
    TemporalProperty,
)


@dataclass(frozen=True, slots=True)
class Synthesised:
    value: object
    rule: str


FORMAT_WITNESSES: dict[str, str] = {
    "uuid": "7f1c1f52-2f58-4a4e-9b43-0c1a3c1b0a11",
    "ulid": "01ARZ3NDEKTSV4RRFFQ69G5FAV",
    "email": "user@example.com",
    "url": "https://example.com",
    "uri": "https://example.com",
    "hostname": "example.com",
    "ip": "2001:db8::1",
    "ipv4": "192.0.2.1",
    "ipv6": "2001:db8::1",
    "phone": "+254712345678",
    "e164": "+254712345678",
    "slug": "example",
    "hex-color": "#336699",
    "base64": "ZXhhbXBsZQ==",
    "hex": "deadbeef",
    "semver": "1.0.0",
    "mime-type": "application/json",
    "locale": "en-US",
    "language-tag": "en",
    "country-code": "US",
    "currency-code": "USD",
    "path": "/example",
    "file-path": "/example/file.txt",
    "file-name": "file.txt",
    "regex": "^.*$",
    "html": "<p>example</p>",
    "markdown": "example",
    "json": "{}",
    "yaml": "key: value",
    "xml": "<example/>",
    "csv": "a,b",
}
# `jwt` has no short fixed witness; it stays unset.

_WORD = "example"
_NEGATED_CANDIDATES = "a0Z_-. "
_MAX_REPEAT_FILL = 64

TEMPORAL_WITNESSES: dict[str, str] = {
    "date": "2026-01-15",
    "time": "10:30:00",
    "date-time": "2026-01-15T10:30:00",
    "zoned-date-time": "2026-01-15T10:30:00+03:00",
    "duration": "P1D",
    "interval": "2026-01-15T10:30:00Z/2026-01-16T10:30:00Z",
    "year-month": "2026-01",
    "month-day": "--01-15",
}
_FRACTION = {"second": "", "millisecond": ".000", "microsecond": ".000000"}


def synthesise(item: object) -> Synthesised | None:
    """A witness for one property definition, or None when there is none that is safe to give."""
    if isinstance(item, StringProperty):
        return _string(item)
    if isinstance(item, NumberProperty):
        return _number(item)
    if isinstance(item, BooleanProperty):
        return Synthesised(True, "boolean")
    if isinstance(item, TemporalProperty):
        return _temporal(item)
    return None


# -- strings ---------------------------------------------------------------------------------------


def _bounds(length: Any) -> tuple[int, int | None]:
    if length is None:
        return 0, None
    if length.exact is not None:
        return length.exact, length.exact
    return length.min or 0, length.max


def _fits(text: str, bounds: tuple[int, int | None]) -> bool:
    low, high = bounds
    return len(text) >= low and (high is None or len(text) <= high)


def _satisfies(text: str, item: StringProperty) -> bool:
    if not _fits(text, _bounds(item.length)):
        return False
    pattern = item.pattern
    if pattern is None:
        return True
    try:
        if pattern.match and not all(re.search(expression, text) for expression in pattern.match):
            return False
    except re.error:
        return False
    if pattern.starts and not any(text.startswith(prefix) for prefix in pattern.starts):
        return False
    if pattern.ends and not any(text.endswith(suffix) for suffix in pattern.ends):
        return False
    if pattern.allow and text not in pattern.allow:
        return False
    return not (pattern.deny and text in pattern.deny)


def _string(item: StringProperty) -> Synthesised | None:
    if item.kind == "format":
        witness = FORMAT_WITNESSES.get(item.format or "")
        if witness is not None and _satisfies(witness, item):
            return Synthesised(witness, f"format:{item.format}")
        return None
    pattern = item.pattern
    bounds = _bounds(item.length)
    if pattern is not None and pattern.allow:
        for candidate in pattern.allow:
            if _satisfies(candidate, item):
                return Synthesised(candidate, "pattern:allow")
        return None
    candidates: list[str] = []
    if pattern is not None and pattern.match:
        walked = _pattern_witnesses(pattern.match[0], bounds)
        candidates.extend(walked)
        rule = "pattern:match"
    else:
        rule = "length" if item.length is not None else "text"
        low, high = bounds
        size = min(max(len(_WORD), low), high) if high is not None else max(len(_WORD), low)
        base = (_WORD * (size // len(_WORD) + 1))[: max(size, 1)]
        candidates.append(base)
    if pattern is not None and (pattern.starts or pattern.ends) and not pattern.match:
        rule = "pattern:affix"
        head = pattern.starts[0] if pattern.starts else ""
        tail = pattern.ends[0] if pattern.ends else ""
        low = bounds[0]
        fill = _WORD * (max(low - len(head) - len(tail), 0) // len(_WORD) + 1)
        candidates = [head + fill[: max(low - len(head) - len(tail), 0)] + tail]
    for candidate in candidates:
        if _satisfies(candidate, item):
            return Synthesised(candidate, rule)
    return None


def _pattern_witnesses(expression: str, bounds: tuple[int, int | None]) -> list[str]:
    """Witnesses for one expression: the shortest walk, then walks with repeats stretched to the bounds."""
    try:
        from re import _parser as parser  # type: ignore[attr-defined]

        tree = parser.parse(expression)
    except Exception:
        return []
    found: list[str] = []
    for extra in (0, 1, 2, 4, 8, 16, _MAX_REPEAT_FILL):
        try:
            found.append(_walk(tree, extra))
        except _NoWitness:
            return []
    seen: dict[str, None] = {}
    for item in found:
        seen.setdefault(item, None)
    return list(seen)


class _NoWitness(Exception):
    pass


def _walk(tree: Any, extra: int) -> str:
    out: list[str] = []
    for op, arg in tree:
        name = str(op)
        if name == "LITERAL":
            out.append(chr(arg))
        elif name == "NOT_LITERAL":
            out.append(next(c for c in _NEGATED_CANDIDATES if ord(c) != arg))
        elif name == "ANY":
            out.append("a")
        elif name == "IN":
            out.append(_class_char(arg))
        elif name == "CATEGORY":
            out.append(_category_char(arg))
        elif name in {"MAX_REPEAT", "MIN_REPEAT"}:
            low, high, body = arg
            count = low + extra
            if high is not None and str(high) != "MAXREPEAT":
                count = min(count, int(high))
            out.append("".join(_walk(body, extra) for _ in range(count)))
        elif name == "SUBPATTERN":
            out.append(_walk(arg[-1], extra))
        elif name == "BRANCH":
            out.append(_walk(arg[1][0], extra))
        elif name == "AT":
            continue
        else:  # lookarounds, back-references, conditionals: no simple witness
            raise _NoWitness
    return "".join(out)


def _class_char(items: Any) -> str:
    negate = any(str(op) == "NEGATE" for op, _ in items)
    allowed: list[str] = []
    for op, arg in items:
        name = str(op)
        if name == "LITERAL":
            allowed.append(chr(arg))
        elif name == "RANGE":
            allowed.append(chr(arg[0]))
        elif name == "CATEGORY":
            allowed.append(_category_char(arg))
    if not negate:
        if not allowed:
            raise _NoWitness
        return allowed[0]
    for candidate in _NEGATED_CANDIDATES:
        if all(not _in_item(candidate, item) for item in items if str(item[0]) != "NEGATE"):
            return candidate
    raise _NoWitness


def _in_item(char: str, item: tuple[Any, Any]) -> bool:
    name = str(item[0])
    if name == "LITERAL":
        return char == chr(item[1])
    if name == "RANGE":
        return bool(item[1][0] <= ord(char) <= item[1][1])
    if name == "CATEGORY":
        return _category_char(item[1]) == char or bool(
            re.fullmatch(_CATEGORY_CLASS.get(str(item[1]), "$^"), char)
        )
    return False


_CATEGORY_CLASS = {
    "CATEGORY_DIGIT": r"\d",
    "CATEGORY_WORD": r"\w",
    "CATEGORY_SPACE": r"\s",
}


def _category_char(category: Any) -> str:
    name = str(category)
    if name == "CATEGORY_DIGIT":
        return "0"
    if name == "CATEGORY_WORD":
        return "a"
    if name == "CATEGORY_SPACE":
        return " "
    if name == "CATEGORY_NOT_DIGIT" or name == "CATEGORY_NOT_WORD":
        return "a" if name == "CATEGORY_NOT_DIGIT" else "-"
    if name == "CATEGORY_NOT_SPACE":
        return "a"
    raise _NoWitness


# -- numbers ---------------------------------------------------------------------------------------


def _integer_limits(item: NumberProperty) -> tuple[int | None, int | None]:
    if item.kind != "integer" or item.bits is None:
        return None, None
    if item.unsigned:
        return 0, 2**item.bits - 1
    return -(2 ** (item.bits - 1)), 2 ** (item.bits - 1) - 1


def _number(item: NumberProperty) -> Synthesised | None:
    low = item.range.min if item.range is not None else None
    high = item.range.max if item.range is not None else None
    limit_low, limit_high = _integer_limits(item)
    if limit_low is not None and (low is None or low < limit_low):
        low = limit_low
    if limit_high is not None and (high is None or high > limit_high):
        high = limit_high
    whole = item.kind == "integer" or item.format == "money"
    if low is not None:
        start: float = math.ceil(low) if whole else low
    elif high is not None:
        start = min(1, math.floor(high) if whole else high)
    else:
        start = 1
    step = item.multiple_of
    if step is not None:
        start = math.ceil(start / step) * step
        if whole and not float(step).is_integer():
            return None
    if high is not None and start > high:
        return None
    if low is not None and start < low:
        return None
    if (
        item.kind == "decimal"
        and item.precision is not None
        and item.scale is not None
        and len(str(int(abs(start)))) > item.precision - item.scale
    ):
        return None
    value: float | int
    if whole or (item.kind == "decimal" and float(start).is_integer()):
        value = int(start)
    else:
        value = float(start)
    return Synthesised(value, f"number:{item.kind}")


# -- temporal --------------------------------------------------------------------------------------


def _temporal(item: TemporalProperty) -> Synthesised | None:
    if item.past is not None or item.future is not None:
        return None  # relative to the clock: not deterministic
    bounds = item.range
    if bounds is not None:
        for bound in (bounds.min, bounds.max):
            if bound is None:
                continue
            if not isinstance(bound.root, str):
                return None  # a named expression: not readable here
            return Synthesised(bound.root, "temporal:range")
    if item.kind in {"instant", "zoned-date-time"}:
        fraction = _FRACTION.get(item.precision or "second", "")
        if item.kind == "instant":
            return Synthesised(f"2026-01-15T10:30:00{fraction}Z", "temporal:instant")
        return Synthesised(f"2026-01-15T10:30:00{fraction}+03:00", "temporal:zoned-date-time")
    witness = TEMPORAL_WITNESSES.get(item.kind)
    return None if witness is None else Synthesised(witness, f"temporal:{item.kind}")


_DATE_PREFIX = re.compile(r"^(\d{4}-\d\d-\d\d)(.*)$")


def shifted(value: object, step: int) -> object | None:
    """The next (step 1) or previous (step -1) value of a number, date or date-time, else None.

    Used to put two equal witnesses in order when a rule asks for a strict order between them.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value + step
    if isinstance(value, str):
        match = _DATE_PREFIX.match(value)
        if match is not None:
            try:
                moved = date.fromisoformat(match.group(1)) + timedelta(days=step)
            except ValueError:
                return None
            return f"{moved.isoformat()}{match.group(2)}"
    return None


def allows(item: object, value: object) -> bool:
    """Whether a number or temporal value still meets the property's own bounds (used after a shift)."""
    if isinstance(item, NumberProperty):
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return False
        low = item.range.min if item.range is not None else None
        high = item.range.max if item.range is not None else None
        limit_low, limit_high = _integer_limits(item)
        low = limit_low if low is None else low if limit_low is None else max(low, limit_low)
        high = limit_high if high is None else high if limit_high is None else min(high, limit_high)
        if (low is not None and value < low) or (high is not None and value > high):
            return False
        if item.kind == "integer" and not float(value).is_integer():
            return False
        return item.multiple_of is None or (value / item.multiple_of).is_integer()
    if isinstance(item, TemporalProperty):
        if item.past is not None or item.future is not None:
            return False
        bounds = item.range
        if bounds is None or not isinstance(value, str):
            return bounds is None
        for bound, below in ((bounds.min, True), (bounds.max, False)):
            if bound is None:
                continue
            if not isinstance(bound.root, str):
                return False
            if (value < bound.root) if below else (value > bound.root):
                return False
        return True
    return False
