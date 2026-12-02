"""Typed JSON contract values used at Dryv boundaries.

Raw ``dict`` / ``list`` JSON values are accepted only by runtime parsers. Contract
objects use these immutable typed shapes instead.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TypeAlias

JsonScalar: TypeAlias = str | int | float | bool | None


@dataclass(frozen=True, slots=True)
class JsonArray:
    items: tuple[JsonValue, ...] = ()

    def __post_init__(self) -> None:
        for index, item in enumerate(self.items):
            validate_json_value(item, f"items[{index}]")


@dataclass(frozen=True, slots=True)
class JsonField:
    name: str
    value: JsonValue

    def __post_init__(self) -> None:
        if not isinstance(self.name, str):
            raise TypeError("JSON field name must be a string")
        validate_json_value(self.value, f"field {self.name!r}")


@dataclass(frozen=True, slots=True)
class JsonObject:
    fields: tuple[JsonField, ...] = ()

    def __post_init__(self) -> None:
        if not all(isinstance(field, JsonField) for field in self.fields):
            raise TypeError("JSON object fields must be JsonField values")
        names = tuple(field.name for field in self.fields)
        if len(set(names)) != len(names):
            raise ValueError("JSON object field names must be unique")


JsonValue: TypeAlias = JsonScalar | JsonArray | JsonObject


def validate_json_value(value: JsonValue, field: str = "value") -> None:
    """Validate a typed JSON value without accepting untyped mappings."""

    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{field} must not contain NaN or Infinity")
        return
    if isinstance(value, JsonArray):
        for index, array_item in enumerate(value.items):
            validate_json_value(array_item, f"{field}[{index}]")
        return
    if isinstance(value, JsonObject):
        for object_field in value.fields:
            validate_json_value(object_field.value, f"{field}.{object_field.name}")
        return
    raise TypeError(f"{field} must be a typed JsonValue")
