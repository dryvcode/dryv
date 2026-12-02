"""Adapt Dryv's typed JSON values to Jinja's mapping/sequence interfaces."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import overload

from dryv_api.contracts.json import JsonArray, JsonObject, JsonValue


def _view(value: JsonValue) -> object:
    if isinstance(value, JsonObject):
        return JsonObjectView(value)
    if isinstance(value, JsonArray):
        return JsonArrayView(value)
    return value


@dataclass(frozen=True, slots=True)
class JsonObjectView(Mapping[str, object]):
    value: JsonObject

    def __getitem__(self, key: str) -> object:
        for field in self.value.fields:
            if field.name == key:
                return _view(field.value)
        raise KeyError(key)

    def __getattr__(self, key: str) -> object:
        try:
            return self[key]
        except KeyError as exc:
            raise AttributeError(key) from exc

    def __iter__(self) -> Iterator[str]:
        return (field.name for field in self.value.fields)

    def __len__(self) -> int:
        return len(self.value.fields)


@dataclass(frozen=True, slots=True)
class JsonArrayView(Sequence[object]):
    value: JsonArray

    @overload
    def __getitem__(self, index: int) -> object: ...

    @overload
    def __getitem__(self, index: slice) -> Sequence[object]: ...

    def __getitem__(self, index: int | slice) -> object | Sequence[object]:
        if isinstance(index, slice):
            return tuple(_view(item) for item in self.value.items[index])
        return _view(self.value.items[index])

    def __len__(self) -> int:
        return len(self.value.items)


def json_default(value: object) -> object:
    """Unwrap typed context views only at the JSON serialization boundary."""
    if isinstance(value, JsonObjectView):
        return dict(value.items())
    if isinstance(value, JsonArrayView):
        return list(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")
