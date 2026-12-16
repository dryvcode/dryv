"""Typed interaction declarations. Parts describe contracts, never UI execution."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, Literal, Self, TypeVar, overload

from dryv.author.contracts import DeclRef, NoteState, ViewRole, ViewState
from dryv.author.contracts.foundation.metadata import KindChoice
from dryv.author.modules.behavior.operations import (
    ArrayOutput,
    InputField,
    InputPort,
    Operation,
    OutputPort,
    ValueOutput,
)
from dryv.author.modules.foundation.contexts import Context, ObjectSlot, ScalarSlot, Slot, slots
from dryv.author.modules.foundation.core import AuthoringError, Ref, normalize_tags, require_text
from dryv.author.modules.foundation.metadata import explanation_kind
from dryv.author.modules.interaction.interaction import (
    CollectPart,
    InvokePart,
    PartDeclaration,
    PresentPart,
    SurfaceDeclaration,
    SurfaceKind,
    input_from,
    output_from,
)
from dryv.author.modules.interaction.interaction import ViewDeclaration as _ViewDeclaration
from dryv.author.modules.interaction.interaction import part as _part
from dryv.author.modules.interaction.interaction import view as _view
from dryv.author.modules.schema.fields import Field, FieldInfo, ProjectionSchema, Schema

T = TypeVar("T")
S = TypeVar("S", bound=Schema)
P = TypeVar("P")
Q = TypeVar("Q")


def _field_path(
    schema: type[Schema] | ProjectionSchema | None, fields: tuple[FieldInfo, ...]
) -> str:
    if not fields:
        raise AuthoringError("Interaction field paths must not be empty")
    names: list[str] = []
    current = schema
    for index, field in enumerate(fields):
        if not isinstance(current, type) or field.owner not in current.__mro__:
            raise AuthoringError("Interaction field path belongs to another schema")
        names.append(field.name)
        if index + 1 < len(fields):
            if field.spec.to_state().array is not None:
                raise AuthoringError("Interaction selection paths cannot traverse arrays")
            shape = field._shape
            current = (
                shape if isinstance(shape, (type, ProjectionSchema)) or shape is None else shape()
            )
    return ".".join(names)


def _selection(
    schema: type[Schema] | ProjectionSchema | None,
    fields: tuple[FieldInfo | tuple[FieldInfo, ...], ...],
) -> tuple[str, ...]:
    paths = tuple(
        _field_path(schema, field if isinstance(field, tuple) else (field,)) for field in fields
    )
    if not paths or len(set(paths)) != len(paths):
        raise AuthoringError("Interaction selection requires distinct field paths")
    return paths


class Surface:
    def __init__(self, kind: SurfaceKind) -> None:
        self.raw = SurfaceDeclaration(kind)
        self.ref: Ref | None = None

    def description(self, text: str) -> Self:
        self.raw.description(text)
        return self

    def tags(self, *values: str) -> Self:
        self.raw.tags(*values)
        return self

    def notes(self, kind: KindChoice, text: str) -> Self:
        self.raw.notes(explanation_kind(kind), text)
        return self

    def reference(self) -> Ref:
        if self.ref is None:
            raise AuthoringError("Surface must be registered")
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
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []

    def description(self, text: str) -> Self:
        self.description_text = text
        return self

    def tags(self, *values: str) -> Self:
        self._tags = normalize_tags(values, "part tags")
        return self

    def notes(self, kind: KindChoice, text: str) -> Self:
        self._explanations.append(
            NoteState(explanation_kind(kind), require_text(text, "part explanation"))
        )
        return self

    def build(self, view: View) -> PartDeclaration:
        raise NotImplementedError

    def require(self, value: ViewValue[T]) -> str:
        if self.owner is None or value.view is not self.owner:
            raise AuthoringError("Part context belongs to another view")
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
            raise AuthoringError("Interaction context requires a local whole input port")
        if port.index in self.bindings:
            raise AuthoringError("Duplicate interaction input binding")
        self.bindings[port.index] = cast(ViewValue[object], value)
        return self

    def contexts(self) -> dict[int, str]:
        return {index: self.require(value) for index, value in self.bindings.items()}


class Present(OperationPart):
    def __init__(self, source: OutputPort[S] | ValueOutput[T] | ArrayOutput[T]) -> None:
        # Port refs contain identity; resolve the registered declaration through the adapter boundary.
        super().__init__(source.ref.operation)
        self.source = source.ref
        self.operation_identity = source.ref.operation
        self.schema = source.schema if isinstance(source, (OutputPort, ArrayOutput)) else None
        self.fields: tuple[str, ...] | None = None
        self.collection_kind: Literal["list", "table"] | None = None

    def select(self, *fields: FieldInfo | tuple[FieldInfo, ...]) -> Self:
        self.fields = _selection(self.schema, fields)
        return self

    def collection(self, value: Literal["list", "table"]) -> Self:
        self.collection_kind = value
        return self

    def build(self, view: View) -> PartDeclaration:
        raw: PresentPart = _part.present(
            output_from(
                self.source,
                self.fields,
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
        self.fields: tuple[str, ...] | None = None
        self.bindings: dict[str, ViewValue[object]] = {}
        self.flow_kind: Literal["inline", "overlay", "destination"] | None = None

    def select(self, *fields: FieldInfo | tuple[FieldInfo, ...]) -> Self:
        self.fields = _selection(self.target.schema, fields)
        return self

    def bind(
        self, target: Field[T], value: ViewValue[T], *, within: tuple[FieldInfo, ...] = ()
    ) -> Self:
        from typing import cast

        path = _field_path(self.target.schema, (*within, target))
        if path in self.bindings:
            raise AuthoringError("Invalid or duplicate collection context binding")
        self.bindings[path] = cast(ViewValue[object], value)
        return self

    def flow(self, value: Literal["inline", "overlay", "destination"]) -> Self:
        self.flow_kind = value
        return self

    def build(self, view: View) -> PartDeclaration:
        if self.bindings and self.fields is None:
            raise AuthoringError("Collection context requires explicit collected fields")
        if self.fields is not None and set(self.bindings) & set(self.fields):
            raise AuthoringError("Collected fields and contextual fields must be separate")
        raw: CollectPart = _part.collect(
            input_from(
                self.target.ref,
                self.fields,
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
        raw: InvokePart = _part.invoke(self.operation_handle.reference(), self.contexts())
        if self.emphasis_kind is not None:
            raw.emphasis(self.emphasis_kind)
        return raw


class View:
    def __init__(self, *, contexts: type[Context] | None = None) -> None:
        self.contexts = contexts
        self.parts: dict[str, Part] = {}
        self.ref: Ref | None = None
        self.raw = ViewDeclaration(self)

    @overload
    def context(self, slot: ScalarSlot[T]) -> ViewValue[T]: ...

    @overload
    def context(self, slot: ObjectSlot[S]) -> ViewValue[S]: ...

    def context(self, slot: ScalarSlot[T] | ObjectSlot[S]) -> ViewValue[T] | ViewValue[S]:
        if slot.owner is not self.contexts or slot.owner is None:
            raise AuthoringError("Context slot belongs to another view declaration")
        return ViewValue(self, slot)

    def part(self, name: str, value: Part) -> Self:
        if value.owner is not None or name in self.parts or not name:
            raise AuthoringError("Part reused or duplicate/empty part name")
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
            raise AuthoringError("View must be registered")
        return self.ref


class ViewDeclaration(_ViewDeclaration):
    def __init__(self, authored: View) -> None:
        super().__init__()
        self.authored = authored

    def to_state(self) -> ViewState:
        from dataclasses import replace

        value = self.authored
        raw = _view()
        raw.identity = self.identity
        if value.contexts is not None:
            raw.contexts({name: item.reference() for name, item in slots(value.contexts).items()})
        for name, part in value.parts.items():
            built = part.build(value)
            if part.description_text is not None:
                built.description(part.description_text)
            built.tags(*part._tags)
            for explanation in part._explanations:
                built.notes(explanation.kind, explanation.text)
            raw.parts({name: built})
        state = super().to_state()
        return replace(state, context=raw.to_state().context, parts=raw.to_state().parts)


__all__ = ["Collect", "Invoke", "Part", "Present", "Presentation", "Surface", "View", "ViewValue"]
