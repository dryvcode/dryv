"""Typed storage change sources. They do not introduce schema relationships."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, Literal, TypeVar

from dryv.author.contracts import ChangeBindingState
from dryv.author.modules.behavior.operations import InputField
from dryv.author.modules.schema.fields import Field, FieldInfo
from dryv.author.modules.schema.schemas import change_binding

T = TypeVar("T")
R = TypeVar("R")


@dataclass(frozen=True)
class ChangeInfo:
    source: Literal["current", "previous", "change-id"]
    field: FieldInfo | None = None

    def state(self) -> ChangeBindingState:
        return change_binding(self.source, *((self.field.name,) if self.field is not None else ()))


@dataclass(frozen=True)
class Change(ChangeInfo, Generic[T]):
    @staticmethod
    def current(field: Field[R]) -> Change[R]:
        field.reference()
        return Change("current", field)

    @staticmethod
    def previous(field: Field[R]) -> Change[R]:
        field.reference()
        return Change("previous", field)

    @staticmethod
    def id() -> Change[str]:
        return Change("change-id")


@dataclass(frozen=True)
class HookBinding:
    target: InputFieldInfo
    value: ChangeInfo


class InputFieldInfo:
    def __init__(self, target: InputField[T]) -> None:
        self.port, self.field = target.port, target.field


def binding(target: InputField[T], source: Change[T]) -> HookBinding:
    return HookBinding(InputFieldInfo(target), source)
