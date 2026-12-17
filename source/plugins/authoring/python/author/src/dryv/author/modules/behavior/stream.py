"""`Stream(Chunk)`: values that arrive over time, written on an operation's output."""

from __future__ import annotations

from typing import Generic, TypeVar

T = TypeVar("T")


class Stream(Generic[T]):
    """`output = Stream(LogLine)` makes the output a sequence that arrives over time."""

    __slots__ = ("value",)

    def __init__(self, value: T) -> None:
        self.value = value
