"""Per-object memo for results that depend only on one frozen object."""

from __future__ import annotations

from collections.abc import Callable
from typing import Generic, TypeVar

T = TypeVar("T")
R = TypeVar("R")


class ObjectMemo(Generic[T, R]):
    """Remember `compute(obj)` for as long as `obj` is listed.

    The key is the object's identity (hashing a frozen model would serialise it). The memo holds the
    object, so its id cannot be reused while it is listed; past `limit` entries the memo starts over, which
    only costs a recomputation.
    """

    def __init__(self, compute: Callable[[T], R], limit: int = 4096) -> None:
        self._compute = compute
        self._limit = limit
        self._items: dict[int, tuple[T, R]] = {}

    def __call__(self, obj: T) -> R:
        cached = self._items.get(id(obj))
        if cached is not None and cached[0] is obj:
            return cached[1]
        result = self._compute(obj)
        if len(self._items) >= self._limit:
            self._items.clear()
        self._items[id(obj)] = (obj, result)
        return result
