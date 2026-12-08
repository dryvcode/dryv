"""Typed interaction declarations. Parts describe contracts, never UI execution."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, Literal, Self, TypeVar, overload

import dryv.author as author
from dryv.author.interaction import (
    CollectPart,
    InvokePart,
    PartDeclaration,
    PresentPart,
    SurfaceKind,
)
from dryv.author.state import DeclRef, ViewRole, ViewState

from .contexts import Context, ObjectSlot, ScalarSlot, Slot, slots
from .foundation import Field, FieldInfo, Schema
from .operations import InputField, InputPort, Operation, OutputPort, ValueOutput

T = TypeVar("T")
S = TypeVar("S", bound=Schema)
P = TypeVar("P")
Q = TypeVar("Q")


class Surface:
    def __init__(self, kind: SurfaceKind) -> None:
        self.raw = author.SurfaceDeclaration(kind)
        self.ref: author.Ref | None = None

    def description(self, text: str) -> Self:
        self.raw.description(text)
        return self

    def reference(self) -> author.Ref:
        if self.ref is None:
            raise author.AuthoringError("Surface must be registered")
        return self.ref


@dataclass(frozen=True)
class ViewValue(Generic[T]):
    view: View
    slot: Slot


@dataclass(frozen=True)
class Presentation:
    view: View
    name: str


class Part:
    def __init__(self) -> None:
        self.owner: View | None = None
        self.description_text: str | None = None

    def description(self, text: str) -> Self:
        self.description_text = text
        return self

    def build(self, view: View) -> PartDeclaration:
        raise NotImplementedError

    def require(self, value: ViewValue[T]) -> str:
        if self.owner is None or value.view is not self.owner:
            raise author.AuthoringError("Part context belongs to another view")
        return value.slot.name


class OperationPart(Part):
    def __init__(self, operation: DeclRef) -> None:
        super().__init__()
        self.operation_ref = operation
        self.bindings: dict[int, ViewValue[object]] = {}

    @overload
    def bind(self, target: InputField[T], value: ViewValue[T]) -> Self: ...

    @overload
    def bind(self, target: InputPort[S], value: ViewValue[S]) -> Self: ...

    def bind(
        self, target: InputField[T] | InputPort[S], value: ViewValue[T] | ViewValue[S]
    ) -> Self:
        from typing import cast

        port = target.port if isinstance(target, InputField) else target.ref
        if port.operation != self.operation_ref or port.field is not None:
            raise author.AuthoringError("Interaction context requires a local whole input port")
        if port.index in self.bindings:
            raise author.AuthoringError("Duplicate interaction input binding")
        self.bindings[port.index] = cast(ViewValue[object], value)
        return self

    def contexts(self) -> dict[int, str]:
        return {index: self.require(value) for index, value in self.bindings.items()}


class Present(OperationPart):
    def __init__(self, source: OutputPort[S] | ValueOutput[T]) -> None:
        # Port refs contain identity; resolve the registered declaration through the adapter boundary.
        super().__init__(source.ref.operation)
        self.source = source.ref
        self.operation_identity = source.ref.operation
        self.schema = source.schema if isinstance(source, OutputPort) else None
        self.fields: tuple[FieldInfo, ...] | None = None
        self.collection_kind: Literal["list", "table"] | None = None

    def select(self, *fields: FieldInfo) -> Self:
        if not fields or len({item.name for item in fields}) != len(fields):
            raise author.AuthoringError("Presentation requires distinct selected fields")
        if any(field.owner is not self.schema for field in fields):
            raise author.AuthoringError("Presentation field belongs to another output schema")
        self.fields = fields
        return self

    def collection(self, value: Literal["list", "table"]) -> Self:
        self.collection_kind = value
        return self

    def build(self, view: View) -> PartDeclaration:
        raw: PresentPart = author.part.present(
            author.output_from(
                self.source,
                None if self.fields is None else tuple(field.name for field in self.fields),
            )
        )
        if self.collection_kind is not None:
            raw.collection(self.collection_kind)
        raw.context(self.contexts())
        return raw


class Collect(Part, Generic[S]):
    def __init__(self, target: InputPort[S]) -> None:
        super().__init__()
        self.target = target
        self.fields: tuple[FieldInfo, ...] | None = None
        self.bindings: dict[str, ViewValue[object]] = {}
        self.flow_kind: Literal["inline", "overlay", "destination"] | None = None

    def select(self, *fields: FieldInfo) -> Self:
        if not fields or len({item.name for item in fields}) != len(fields):
            raise author.AuthoringError("Collection requires distinct fields")
        if any(field.owner is not self.target.schema for field in fields):
            raise author.AuthoringError("Collection field belongs to another input schema")
        self.fields = fields
        return self

    def bind(self, target: Field[T], value: ViewValue[T]) -> Self:
        from typing import cast

        if target.owner is not self.target.schema or target.name in self.bindings:
            raise author.AuthoringError("Invalid or duplicate collection context binding")
        self.bindings[target.name] = cast(ViewValue[object], value)
        return self

    def flow(self, value: Literal["inline", "overlay", "destination"]) -> Self:
        self.flow_kind = value
        return self

    def build(self, view: View) -> PartDeclaration:
        if self.bindings and self.fields is None:
            raise author.AuthoringError("Collection context requires explicit collected fields")
        if self.fields is not None and set(self.bindings) & {field.name for field in self.fields}:
            raise author.AuthoringError("Collected fields and contextual fields must be separate")
        raw: CollectPart = author.part.collect(
            author.input_from(
                self.target.ref,
                None if self.fields is None else tuple(field.name for field in self.fields),
                {name: self.require(value) for name, value in self.bindings.items()},
            )
        )
        if self.flow_kind is not None:
            raw.flow(self.flow_kind)
        return raw


class Invoke(OperationPart):
    def __init__(self, operation: Operation[P, Q]) -> None:
        super().__init__(operation.raw.ref())
        self.operation_handle = operation
        self.emphasis_kind: Literal["normal", "primary", "danger"] | None = None

    def emphasis(self, value: Literal["normal", "primary", "danger"]) -> Self:
        self.emphasis_kind = value
        return self

    def build(self, view: View) -> PartDeclaration:
        raw: InvokePart = author.part.invoke(self.operation_handle.reference(), self.contexts())
        if self.emphasis_kind is not None:
            raw.emphasis(self.emphasis_kind)
        return raw


class View:
    def __init__(self, *, contexts: type[Context] | None = None) -> None:
        self.contexts = contexts
        self.parts: dict[str, Part] = {}
        self.ref: author.Ref | None = None
        self.raw = ViewDeclaration(self)

    @overload
    def context(self, slot: ScalarSlot[T]) -> ViewValue[T]: ...

    @overload
    def context(self, slot: ObjectSlot[S]) -> ViewValue[S]: ...

    def context(self, slot: ScalarSlot[T] | ObjectSlot[S]) -> ViewValue[T] | ViewValue[S]:
        if slot.owner is not self.contexts or slot.owner is None:
            raise author.AuthoringError("Context slot belongs to another view declaration")
        return ViewValue(self, slot)

    def part(self, name: str, value: Part) -> Self:
        if value.owner is not None or name in self.parts or not name:
            raise author.AuthoringError("Part reused or duplicate/empty part name")
        value.owner = self
        self.parts[name] = value
        return self

    def presentation(
        self,
        name: str,
        surface: Surface,
        *,
        layout: Literal["flow", "master-detail"] | None = None,
        peers: tuple[View, ...] = (),
    ) -> Presentation:
        self.raw.presentation(
            name,
            surface.reference(),
            layout=layout,
            peers=tuple(view.reference() for view in peers),
        )
        return Presentation(self, name)

    def description(self, text: str) -> Self:
        self.raw.description(text)
        return self

    def role(self, value: ViewRole) -> Self:
        self.raw.role(value)
        return self

    def reference(self) -> author.Ref:
        if self.ref is None:
            raise author.AuthoringError("View must be registered")
        return self.ref


class ViewDeclaration(author.ViewDeclaration):
    def __init__(self, authored: View) -> None:
        super().__init__()
        self.authored = authored

    def to_state(self) -> ViewState:
        from dataclasses import replace

        value = self.authored
        raw = author.view()
        raw.identity = self.identity
        if value.contexts is not None:
            raw.contexts({name: item.reference() for name, item in slots(value.contexts).items()})
        for name, part in value.parts.items():
            built = part.build(value)
            if part.description_text is not None:
                built.description(part.description_text)
            raw.parts({name: built})
        state = super().to_state()
        return replace(state, context=raw.to_state().context, parts=raw.to_state().parts)


__all__ = ["Collect", "Invoke", "Part", "Present", "Presentation", "Surface", "View", "ViewValue"]
