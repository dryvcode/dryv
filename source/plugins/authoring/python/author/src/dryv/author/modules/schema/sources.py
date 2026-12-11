"""Field-local value acquisition contracts; callbacks resolve only during capture."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol, Self, TypeVar

from dryv.author.contracts import (
    FieldSourceBindingState,
    FieldSourceState,
    OperationPortRefState,
    SourceFieldInputState,
    SourceValueInputState,
)
from dryv.author.modules.behavior.operations import ArrayOutput, InputField, OutputPort, ValueOutput
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.schema.fields import Field, FieldInfo, Schema
from dryv.author.modules.schema.schemas import FieldSource

T = TypeVar("T")
S = TypeVar("S", bound=Schema)
Purpose = Literal["value", "resolve", "options"]


class OutputHandle(Protocol):
    @property
    def ref(self) -> OperationPortRefState: ...


class InputHandle(Protocol):
    @property
    def port(self) -> OperationPortRefState: ...


@dataclass(frozen=True)
class CurrentValue:
    """Explicitly bind the containing field's current value."""


@dataclass(frozen=True)
class Binding:
    target: InputHandle
    value: FieldInfo | Callable[[], FieldInfo] | CurrentValue


@dataclass(frozen=True, init=False)
class Source:
    _purpose: Purpose
    _output: OutputHandle
    _bindings: tuple[Binding, ...]

    def __init__(self) -> None:
        raise TypeError("Use Source.value, Source.resolve or Source.options")

    @classmethod
    def _create(cls, purpose: Purpose, output: OutputHandle) -> Self:
        if not isinstance(output, (ValueOutput, OutputPort, ArrayOutput)):
            raise AuthoringError("A field source requires an operation output port")
        value = object.__new__(cls)
        object.__setattr__(value, "_purpose", purpose)
        object.__setattr__(value, "_output", output)
        object.__setattr__(value, "_bindings", ())
        return value

    @staticmethod
    def value(output: ValueOutput[T] | OutputPort[S] | ArrayOutput[T]) -> Source:
        return Source._create("value", output)

    @staticmethod
    def resolve(output: ValueOutput[T] | OutputPort[S] | ArrayOutput[T]) -> Source:
        return Source._create("resolve", output)

    @staticmethod
    def options(output: ValueOutput[T] | OutputPort[S] | ArrayOutput[T]) -> Source:
        return Source._create("options", output)

    @staticmethod
    def current() -> CurrentValue:
        return CurrentValue()

    def input(
        self, target: InputField[T], value: Field[T] | Callable[[], Field[T]] | CurrentValue
    ) -> Source:
        if not isinstance(target, InputField):
            raise AuthoringError("Field source inputs require an operation input field")
        if target.port.operation != self._output.ref.operation:
            raise AuthoringError("Field source input belongs to a different operation")
        if any(binding.target.port == target.port for binding in self._bindings):
            raise AuthoringError("Field source input is already bound")
        result = object.__new__(Source)
        object.__setattr__(result, "_purpose", self._purpose)
        object.__setattr__(result, "_output", self._output)
        object.__setattr__(result, "_bindings", (*self._bindings, Binding(target, value)))
        return result


class SourceAdapter(FieldSource):
    """Keep native authored state inside the lowering adapter."""

    def __init__(self, source: Source | Callable[[], Source]) -> None:
        self._source = source

    def to_state(self) -> FieldSourceState:
        declaration = self._source() if callable(self._source) else self._source
        if not isinstance(declaration, Source):
            raise AuthoringError("A deferred field source must return a Source declaration")
        inputs: list[FieldSourceBindingState] = []
        for binding in declaration._bindings:
            value = binding.value
            source: SourceValueInputState | SourceFieldInputState
            if isinstance(value, CurrentValue):
                source = SourceValueInputState()
            else:
                field = value() if callable(value) else value
                if not isinstance(field, Field):
                    raise AuthoringError("A deferred source input must return a field")
                source = SourceFieldInputState(field.reference())
            inputs.append(FieldSourceBindingState(target=binding.target.port, source=source))
        return FieldSourceState(
            purpose=declaration._purpose,
            output=declaration._output.ref,
            inputs=tuple(inputs) or None,
        )
