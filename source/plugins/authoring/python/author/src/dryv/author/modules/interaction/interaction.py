"""Interaction: surfaces, views, and the closed present/collect/invoke part union."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Literal

from dryv.author.contracts import (
    CollectContextBindingState,
    CollectPartState,
    CollectTargetState,
    DeclRef,
    InvokePartState,
    NoteState,
    OperationInputBindingState,
    OperationPortRefState,
    PartState,
    PresentPartState,
    PresentSourceState,
    SurfaceState,
    ViewContextRefState,
    ViewPresentationState,
    ViewRole,
    ViewState,
)
from dryv.author.modules.foundation.core import (
    AuthoringError,
    Declaration,
    MetadataMixin,
    Ref,
    as_decl_ref,
    require_text,
)
from dryv.author.modules.foundation.properties import VALUE_KINDS

SurfaceKind = Literal["web", "mobile", "desktop", "cli", "embedded"]


class SurfaceDeclaration(Declaration, MetadataMixin):
    def __init__(self, kind: SurfaceKind) -> None:
        super().__init__("surface")
        self._surface_kind: SurfaceKind = kind
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []
        self._description: str | None = None

    def description(self, value: str) -> SurfaceDeclaration:
        self._description = require_text(value, "surface description")
        return self

    def to_state(self) -> SurfaceState:
        return SurfaceState(
            tags=self._metadata_tags(),
            notes=self._metadata_explanations(),
            kind=self._surface_kind,
            group=self._owner_group(),
            description=self._description,
        )


class _SurfaceApi:
    @staticmethod
    def web() -> SurfaceDeclaration:
        return SurfaceDeclaration("web")

    @staticmethod
    def mobile() -> SurfaceDeclaration:
        return SurfaceDeclaration("mobile")

    @staticmethod
    def desktop() -> SurfaceDeclaration:
        return SurfaceDeclaration("desktop")

    @staticmethod
    def cli() -> SurfaceDeclaration:
        return SurfaceDeclaration("cli")

    @staticmethod
    def embedded() -> SurfaceDeclaration:
        return SurfaceDeclaration("embedded")


surface = _SurfaceApi()


def _semantic_path(value: str, field: str) -> tuple[str, ...]:
    segments = tuple(require_text(value, field).split("."))
    if any(not segment for segment in segments):
        raise AuthoringError(f"{field} must not contain empty path segments")
    return segments


def _semantic_paths(values: Sequence[str] | None, field: str) -> tuple[tuple[str, ...], ...] | None:
    if values is None:
        return None
    paths = tuple(_semantic_path(value, field) for value in values)
    if len(set(paths)) != len(paths):
        raise AuthoringError(f"{field} paths must be unique")
    return paths


class OutputFrom:
    def __init__(self, port: OperationPortRefState, select: Sequence[str] | None) -> None:
        if port.direction != "output":
            raise AuthoringError("output_from requires an operation output port")
        self._port = port
        self._select = _semantic_paths(select, "output selector")

    def to_state(self) -> PresentSourceState:
        return PresentSourceState(port=self._port, select=self._select)


def output_from(port: OperationPortRefState, select: Sequence[str] | None = None) -> OutputFrom:
    return OutputFrom(port, select)


class InputFrom:
    def __init__(
        self,
        port: OperationPortRefState,
        collect: Sequence[str] | None,
        context: Mapping[str, str],
    ) -> None:
        if port.direction != "input":
            raise AuthoringError("input_from requires an operation input port")
        self._port = port
        self._collect = _semantic_paths(collect, "input collection selector")
        self._context = {
            _semantic_path(path, "context target path"): require_text(name, "view context name")
            for path, name in context.items()
        }
        if self._context and self._collect is None:
            raise AuthoringError("input_from context bindings require explicit collected paths")

    def to_state(self, view: ViewDeclaration) -> CollectTargetState:
        bindings = tuple(
            CollectContextBindingState(path, view.context_ref(name))
            for path, name in sorted(self._context.items())
        )
        return CollectTargetState(port=self._port, collect=self._collect, context=bindings or None)


def input_from(
    port: OperationPortRefState,
    collect: Sequence[str] | None = None,
    context: Mapping[str, str] | None = None,
) -> InputFrom:
    return InputFrom(port, collect, context or {})


class PartDeclaration(MetadataMixin):
    def __init__(self) -> None:
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []
        self._description: str | None = None
        self._view: ViewDeclaration | None = None

    def description(self, value: str) -> PartDeclaration:
        self._description = require_text(value, "part description")
        return self

    def attach(self, view: ViewDeclaration) -> None:
        if self._view is not None and self._view is not view:
            raise AuthoringError("part is already attached to a view")
        self._view = view

    def _owner(self) -> ViewDeclaration:
        if self._view is None:
            raise AuthoringError("part must be attached to a view before snapshot")
        return self._view

    def to_state(self) -> PartState:
        raise NotImplementedError


class PresentPart(PartDeclaration):
    def __init__(self, source: OutputFrom) -> None:
        super().__init__()
        self._source = source
        self._collection: Literal["list", "table"] | None = None
        self._context: dict[int, str] = {}

    def collection(self, value: Literal["list", "table"]) -> PresentPart:
        self._collection = value
        return self

    def context(self, values: Mapping[int, str]) -> PresentPart:
        """Supply the source operation's input fields (by index) from View context names."""
        self._context = dict(values)
        return self

    def to_state(self) -> PresentPartState:
        view = self._owner()
        source = self._source.to_state()
        bindings = tuple(
            OperationInputBindingState(
                OperationPortRefState(source.port.operation, "input", index),
                view.context_ref(name),
            )
            for index, name in sorted(self._context.items())
        )
        return PresentPartState(
            tags=self._metadata_tags(),
            notes=self._metadata_explanations(),
            source=source,
            description=self._description,
            collection=self._collection,
            context=bindings or None,
        )


class CollectPart(PartDeclaration):
    def __init__(self, target: InputFrom) -> None:
        super().__init__()
        self._target = target
        self._flow: Literal["inline", "overlay", "destination"] | None = None

    def flow(self, value: Literal["inline", "overlay", "destination"]) -> CollectPart:
        self._flow = value
        return self

    def to_state(self) -> CollectPartState:
        return CollectPartState(
            tags=self._metadata_tags(),
            notes=self._metadata_explanations(),
            target=self._target.to_state(self._owner()),
            description=self._description,
            flow=self._flow,
        )


class InvokePart(PartDeclaration):
    def __init__(self, operation: Ref, context: Mapping[int, str]) -> None:
        super().__init__()
        self._operation = as_decl_ref(operation, frozenset({"operation"}), "invoked operation")
        self._context = dict(context)
        self._emphasis: Literal["normal", "primary", "danger"] | None = None

    def emphasis(self, value: Literal["normal", "primary", "danger"]) -> InvokePart:
        self._emphasis = value
        return self

    def to_state(self) -> InvokePartState:
        view = self._owner()
        bindings = tuple(
            OperationInputBindingState(
                OperationPortRefState(self._operation, "input", index), view.context_ref(name)
            )
            for index, name in sorted(self._context.items())
        )
        return InvokePartState(
            tags=self._metadata_tags(),
            notes=self._metadata_explanations(),
            operation=self._operation,
            context=bindings or None,
            description=self._description,
            emphasis=self._emphasis,
        )


class _PartApi:
    @staticmethod
    def present(source: OutputFrom) -> PresentPart:
        return PresentPart(source)

    @staticmethod
    def collect(target: InputFrom) -> CollectPart:
        return CollectPart(target)

    @staticmethod
    def invoke(operation: Ref, context: Mapping[int, str] | None = None) -> InvokePart:
        return InvokePart(operation, context or {})


part = _PartApi()


class ViewDeclaration(Declaration, MetadataMixin):
    def __init__(self) -> None:
        super().__init__("view")
        self._role: ViewRole | None = None
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []
        self._description: str | None = None
        self._context: dict[str, DeclRef] = {}
        self._parts: dict[str, PartDeclaration] = {}
        self._presentations: dict[
            str, tuple[DeclRef, Literal["flow", "master-detail"] | None, tuple[DeclRef, ...] | None]
        ] = {}

    def description(self, value: str) -> ViewDeclaration:
        self._description = require_text(value, "view description")
        return self

    def contexts(self, values: Mapping[str, Ref]) -> ViewDeclaration:
        for name, value in values.items():
            if name in self._context:
                raise AuthoringError(f"duplicate view context: {name}")
            self._context[require_text(name, "view context name")] = as_decl_ref(
                value, VALUE_KINDS, "view context"
            )
        return self

    def has_context(self, name: str) -> bool:
        return name in self._context

    def context_ref(self, name: str) -> ViewContextRefState:
        if name not in self._context:
            raise AuthoringError(f"unknown view context: {name}")
        return ViewContextRefState(self.ref(), name)

    def parts(self, values: Mapping[str, PartDeclaration]) -> ViewDeclaration:
        for name, value in values.items():
            if name in self._parts:
                raise AuthoringError(f"duplicate view part: {name}")
            value.attach(self)
            self._parts[require_text(name, "view part name")] = value
        return self

    def presentation(
        self,
        name: str,
        surface_ref: Ref | SurfaceDeclaration,
        *,
        layout: Literal["flow", "master-detail"] | None = None,
        peers: Sequence[Ref] | None = None,
    ) -> ViewDeclaration:
        if name in self._presentations:
            raise AuthoringError(f"duplicate view presentation: {name}")
        peer_refs = tuple(
            as_decl_ref(value, frozenset({"view"}), "presentation peer") for value in (peers or ())
        )
        self._presentations[require_text(name, "presentation name")] = (
            as_decl_ref(surface_ref, frozenset({"surface"}), "presentation surface"),
            layout,
            peer_refs or None,
        )
        return self

    def presentations(self, values: Mapping[str, Ref | SurfaceDeclaration]) -> ViewDeclaration:
        for name, value in values.items():
            self.presentation(name, value)
        return self

    def role(self, value: ViewRole) -> ViewDeclaration:
        self._role = value
        return self

    def to_state(self) -> ViewState:
        return ViewState(
            role=self._role,
            tags=self._metadata_tags(),
            roles=self._metadata_roles(),
            notes=self._metadata_explanations(),
            group=self._owner_group(),
            feature=self._owner_feature(),
            description=self._description,
            context=dict(sorted(self._context.items())),
            parts={name: value.to_state() for name, value in self._parts.items()},
            presentations={
                name: ViewPresentationState(surface=value[0], layout=value[1], peers=value[2])
                for name, value in sorted(self._presentations.items())
            },
        )


def view() -> ViewDeclaration:
    return ViewDeclaration()
