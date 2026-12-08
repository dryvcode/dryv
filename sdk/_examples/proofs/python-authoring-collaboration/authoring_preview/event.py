"""Events and typed emission values are contracts, never executable listeners."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, Protocol, Self, TypeVar, overload

import dryv.author as author
from dryv.author.state import DeclRef, EventRole, ExecutionValueState

from .contexts import Context, ScalarSlot
from .contracts import Policy
from .foundation import Field, FieldInfo, Property, Schema, canonical_literal, fields_of, schema_ref
from .operations import InputField, InputPort, OutputPort, ValueOutput

T = TypeVar("T")
S = TypeVar("S", bound=Schema)
C = TypeVar("C", bound=Context)


class Listener(Protocol):
    def reference(self) -> author.Ref: ...


class Event(Generic[T]):
    @overload
    def __init__(self: Event[S], *, payload: type[S]) -> None: ...

    @overload
    def __init__(self, *, payload: Property[T]) -> None: ...

    @overload
    def __init__(self: Event[None], *, payload: None = None) -> None: ...

    def __init__(self, *, payload: type[Schema] | Property[T] | None = None) -> None:
        self.raw = author.event()
        self.schema: type[Schema] | None = payload if isinstance(payload, type) else None
        if payload is not None:
            self.raw.payload(payload.ref if isinstance(payload, Property) else schema_ref(payload))
        self.ref: author.Ref | None = None

    def listeners(self, *values: Listener) -> Self:
        self.raw.listeners(*(item.reference() for item in values))
        return self

    def description(self, value: str) -> Self:
        self.raw.description(value)
        return self

    def role(self, value: EventRole) -> Self:
        self.raw.role(value)
        return self

    def reference(self) -> author.Ref:
        if self.ref is None:
            raise author.AuthoringError("Event must be registered")
        return self.ref


@dataclass(frozen=True)
class EmissionValue(Generic[T]):
    raw: ExecutionValueState
    owners: tuple[DeclRef, ...] = ()


@dataclass(frozen=True)
class EmissionBinding:
    field: FieldInfo
    raw: ExecutionValueState
    owners: tuple[DeclRef, ...]


class Emission:
    @staticmethod
    @overload
    def input(value: InputField[T]) -> EmissionValue[T]: ...

    @staticmethod
    @overload
    def input(value: InputPort[S]) -> EmissionValue[S]: ...

    @staticmethod
    def input(value: InputField[T] | InputPort[S]) -> EmissionValue[T] | EmissionValue[S]:
        if isinstance(value, InputField):
            return EmissionValue(author.event_input(value.field.name), (value.port.operation,))
        return EmissionValue(author.event_input(), (value.ref.operation,))

    @staticmethod
    @overload
    def output(value: OutputPort[S]) -> EmissionValue[S]: ...

    @staticmethod
    @overload
    def output(value: ValueOutput[T]) -> EmissionValue[T]: ...

    @staticmethod
    def output(value: OutputPort[S] | ValueOutput[T]) -> EmissionValue[S] | EmissionValue[T]:
        return EmissionValue(author.event_output(), (value.ref.operation,))

    @staticmethod
    def policy(policy: Policy[C], slot: ScalarSlot[T]) -> EmissionValue[T]:
        if slot.owner is not policy.context:
            raise author.AuthoringError("Emission slot belongs to a different policy")
        return EmissionValue(author.event_policy(policy.ref, slot.name))

    @staticmethod
    def literal(value: T) -> EmissionValue[T]:
        return EmissionValue(author.event_literal(canonical_literal(value)))

    @staticmethod
    def bind(field: Field[T], value: EmissionValue[T]) -> EmissionBinding:
        field.reference()
        return EmissionBinding(field, value.raw, value.owners)

    @staticmethod
    def object(schema: type[S], *values: EmissionBinding) -> EmissionValue[S]:
        if any(item.field.owner is not schema for item in values):
            raise author.AuthoringError("Emission field belongs to a different schema")
        if len({item.field.name for item in values}) != len(values):
            raise author.AuthoringError("Duplicate emission binding")
        required = {
            name for name, item in fields_of(schema).items() if not item.spec.to_state().optional
        }
        if not required <= {item.field.name for item in values}:
            raise author.AuthoringError("Missing emission bindings")
        return EmissionValue(
            author.event_object({item.field.name: item.raw for item in values}),
            tuple(owner for item in values for owner in item.owners),
        )


__all__ = ["Emission", "EmissionBinding", "EmissionValue", "Event"]
