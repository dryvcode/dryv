"""Events and typed emission values are contracts, never executable listeners."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final, Generic, Self, TypeVar, overload

from dryv.author.contracts import DeclRef, EventDelivery, EventRole, ExecutionValueState
from dryv.author.contracts.foundation.metadata import KindChoice
from dryv.author.modules.behavior.behavior import event, scope_binding
from dryv.author.modules.behavior.execution import (
    event_input,
    event_literal,
    event_object,
    event_output,
    event_policy,
)
from dryv.author.modules.behavior.handles import Policy
from dryv.author.modules.behavior.operations import (
    ArrayOutput,
    InputField,
    InputPort,
    OutputPort,
    ValueOutput,
)
from dryv.author.modules.foundation.contexts import Context, ScalarSlot
from dryv.author.modules.foundation.core import AuthoringError, Ref
from dryv.author.modules.foundation.metadata import explanation_kind
from dryv.author.modules.foundation.property import Property
from dryv.author.modules.foundation.values import canonical_literal
from dryv.author.modules.schema.fields import Field, FieldInfo, Schema, fields_of, schema_ref

T = TypeVar("T")
EventPayload = TypeVar("EventPayload", covariant=True)
S = TypeVar("S", bound=Schema)
C = TypeVar("C", bound=Context)


# Kept with the change and retried, so a reaction may run more than once.
GUARANTEED: Final = "at-least-once"
# Tried once; it may be lost.
BEST: Final = "at-most-once"


class Event(Generic[EventPayload]):
    @overload
    def __init__(self: Event[S], *, payload: type[S]) -> None: ...

    @overload
    def __init__(self, *, payload: Property[EventPayload]) -> None: ...

    @overload
    def __init__(self: Event[None], *, payload: None = None) -> None: ...

    def __init__(self, *, payload: type[Schema] | Property[EventPayload] | None = None) -> None:
        self.raw = event()
        self.schema: type[Schema] | None = (
            payload if isinstance(payload, type) else None if payload is None else payload._shape
        )
        if payload is not None:
            self.raw.payload(payload.ref if isinstance(payload, Property) else schema_ref(payload))
        self.ref: Ref | None = None

    def delivery(self, value: EventDelivery) -> Self:
        """How this event is delivered; otherwise the closest scope decides."""
        self.raw.delivery(value)
        return self

    def live(
        self,
        path: str,
        *policies: Policy[Context] | tuple[Policy[Context], ...],
        across: bool = False,
    ) -> Self:
        """Stream this event to subscribers who pass these policies, before every delivery.

        A payload with a declared owner is scoped by it; `across` sends every event to everyone
        who passes.
        """
        self.raw.live(
            path,
            *(
                tuple(item.ref for item in value) if isinstance(value, tuple) else value.ref
                for value in policies
            ),
            across=across,
        )
        return self

    def live_scope(self, field: Field[T], policy: Policy[C], slot: ScalarSlot[T]) -> Self:
        """Give each subscriber only the events whose field equals their value."""
        if slot.owner is not policy.context:
            raise AuthoringError("Scope slot belongs to a different policy context")
        self.raw.live_scope(scope_binding(field.reference(), policy.ref, slot.name))
        return self

    def description(self, value: str) -> Self:
        self.raw.description(value)
        return self

    def role(self, value: EventRole) -> Self:
        self.raw.role(value)
        return self

    def tags(self, *values: str) -> Self:
        self.raw.tags(*values)
        return self

    def roles(self, *values: str) -> Self:
        self.raw.roles(*values)
        return self

    def notes(self, kind: KindChoice, text: str) -> Self:
        self.raw.notes(explanation_kind(kind), text)
        return self

    def reference(self) -> Ref:
        if self.ref is None:
            raise AuthoringError("Event must be registered")
        return self.ref


def listener_input(*events: Event[Any]) -> type[Schema] | None:
    """The input a listener can take from these events without a mapping.

    One event, or several that carry the same payload schema, supply it entirely. Events whose
    payloads differ are ambiguous: an automatic union could expose more than the listener needs,
    so declare a common accepted shape or a mapping per event. An event with no payload gives
    no input.
    """
    if not events:
        raise AuthoringError("A listener reacts to at least one event")
    schemas = {id(item.schema): item.schema for item in events}
    if len(schemas) != 1:
        raise AuthoringError(
            "Events carry different payloads; give the listener an explicit input shape or "
            "a mapping for each event"
        )
    return next(iter(schemas.values()))


def event_secrets(event: Event[Any]) -> tuple[str, ...]:
    """Payload fields marked sensitive. A payload leaves the producer's boundary: keep it empty."""
    if event.schema is None:
        return ()
    return tuple(
        name
        for name, info in fields_of(event.schema).items()
        if info.spec.to_state().sensitive is True
    )


def require_secret_free(event: Event[Any]) -> Event[Any]:
    """Refuse a payload that carries a sensitive field, naming each one."""
    secrets = event_secrets(event)
    if secrets:
        raise AuthoringError(
            "An event payload cannot carry sensitive fields: " + ", ".join(secrets)
        )
    return event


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
            return EmissionValue(event_input(value.field.name), (value.port.operation,))
        return EmissionValue(event_input(), (value.ref.operation,))

    @staticmethod
    @overload
    def output(value: OutputPort[S]) -> EmissionValue[S]: ...

    @staticmethod
    @overload
    def output(value: ValueOutput[T]) -> EmissionValue[T]: ...

    @staticmethod
    @overload
    def output(value: ArrayOutput[T]) -> EmissionValue[list[T]]: ...

    @staticmethod
    def output(
        value: OutputPort[S] | ValueOutput[T] | ArrayOutput[T],
    ) -> EmissionValue[S] | EmissionValue[T] | EmissionValue[list[T]]:
        return EmissionValue(event_output(), (value.ref.operation,))

    @staticmethod
    def policy(policy: Policy[C], slot: ScalarSlot[T]) -> EmissionValue[T]:
        if slot.owner is not policy.context:
            raise AuthoringError("Emission slot belongs to a different policy")
        return EmissionValue(event_policy(policy.ref, slot.name))

    @staticmethod
    def literal(value: T) -> EmissionValue[T]:
        return EmissionValue(event_literal(canonical_literal(value)))

    @staticmethod
    def bind(field: Field[T], value: EmissionValue[T]) -> EmissionBinding:
        field.reference()
        return EmissionBinding(field, value.raw, value.owners)

    @staticmethod
    def object(schema: type[S], *values: EmissionBinding) -> EmissionValue[S]:
        if any(item.field.owner is not schema for item in values):
            raise AuthoringError("Emission field belongs to a different schema")
        if len({item.field.name for item in values}) != len(values):
            raise AuthoringError("Duplicate emission binding")
        required = {
            name for name, item in fields_of(schema).items() if not item.spec.to_state().optional
        }
        if not required <= {item.field.name for item in values}:
            raise AuthoringError("Missing emission bindings")
        return EmissionValue(
            event_object({item.field.name: item.raw for item in values}),
            tuple(owner for item in values for owner in item.owners),
        )


__all__ = ["BEST", "GUARANTEED", "Emission", "EmissionBinding", "EmissionValue", "Event"]
