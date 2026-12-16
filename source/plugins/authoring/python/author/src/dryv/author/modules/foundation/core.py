"""Declaration base class, typed handles, and shared metadata helpers."""

from __future__ import annotations

import inspect
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Generic, Self, TypeVar

from dryv.author.contracts import (
    DeclarationIdentity,
    DeclarationKind,
    DeclarationState,
    DeclRef,
    GroupState,
    NoteLabel,
    NoteState,
    OperationPortRefState,
    PortDirection,
    SchemaFieldRefState,
    SourceLocation,
    ViewContextRefState,
    WorkflowPortRefState,
    WorkflowStepRefState,
)

if TYPE_CHECKING:
    from dryv.author.modules.composition.composition import FeatureDeclaration, GroupDeclaration


from dryv.author.contracts.diagnostics import AuthoringError as AuthoringError


def require_text(value: str, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AuthoringError(f"{field} must not be empty")
    return value


def require_scoped_key(value: str, field: str) -> str:
    require_text(value, field)
    if "." in value:
        raise AuthoringError(f"{field} must not contain '.'")
    return value


def normalize_tags(values: tuple[str, ...], field: str) -> tuple[str, ...]:
    normalized = [require_text(value, f"{field} entry") for value in values]
    if len(set(normalized)) != len(normalized):
        raise AuthoringError(f"{field} must be unique")
    return tuple(sorted(normalized))


def caller_origin(depth: int = 2) -> SourceLocation | None:
    """Source location of the user code that registered a declaration."""

    frame = inspect.currentframe()
    try:
        for _ in range(depth + 1):
            if frame is None:
                return None
            frame = frame.f_back
        package = Path(__file__).resolve().parent
        while frame is not None and Path(frame.f_code.co_filename).resolve().parent == package:
            frame = frame.f_back
        if frame is None:
            return None
        return SourceLocation(
            path=str(Path(frame.f_code.co_filename).resolve()),
            line=frame.f_lineno,
        )
    finally:
        del frame


COST_WORDS = frozenset({"cheap", "costly"})


class MetadataMixin:
    """Universal semantic metadata: tags and notes."""

    _tags: tuple[str, ...]
    _roles: tuple[str, ...]
    _explanations: list[NoteState]

    def tags(self, *values: str) -> Self:
        self._tags = normalize_tags(values, "tags")
        return self

    def roles(self, *values: str) -> Self:
        """Descriptive words from this concept's own role set; unique and kept sorted.

        A cost word set by `cost` stays; `roles` replaces the other words.
        """
        kept = tuple(role for role in getattr(self, "_roles", ()) if role in COST_WORDS)
        self._roles = normalize_tags((*(str(value) for value in values), *kept), "roles")
        return self

    def cost(self, value: str) -> Self:
        """How much this costs to run: `CHEAP` or `COSTLY`; the last one wins."""
        word = str(value)
        if word not in COST_WORDS:
            raise AuthoringError(f"cost is {' or '.join(sorted(COST_WORDS))}, not {word!r}")
        others = tuple(role for role in getattr(self, "_roles", ()) if role not in COST_WORDS)
        self._roles = normalize_tags((*others, word), "roles")
        return self

    def notes(self, kind: NoteLabel, text: str) -> Self:
        self._explanations.append(NoteState(kind, require_text(text, "explanation")))
        return self

    def _metadata_roles(self) -> tuple[str, ...] | None:
        return self._roles or None

    def _metadata_tags(self) -> tuple[str, ...] | None:
        return self._tags or None

    def _metadata_explanations(self) -> tuple[NoteState, ...] | None:
        return tuple(self._explanations) or None


class Declaration:
    """Base for every registrable authored declaration."""

    kind: DeclarationKind

    def __init__(self, kind: DeclarationKind) -> None:
        self.kind = kind
        self.identity = DeclarationIdentity(f"dryv.{kind}")
        self._group: GroupDeclaration | None = None
        self._feature: FeatureDeclaration | None = None
        self._origin: SourceLocation | None = None

    def to_state(self) -> DeclarationState | GroupState:
        raise NotImplementedError("A registered declaration must provide its typed state")

    def ref(self) -> DeclRef:
        return DeclRef(self.kind, self.identity)

    def _register_group(self, value: GroupDeclaration) -> None:
        if self._group is not None and self._group is not value:
            raise AuthoringError("declaration is already registered in another group")
        self._group = value

    def _register_feature(self, value: FeatureDeclaration) -> None:
        if self._feature is not None and self._feature is not value:
            raise AuthoringError("declaration is already registered in another feature")
        self._feature = value

    def _owner_group(self) -> DeclRef | None:
        return None if self._group is None else self._group.ref()

    def _owner_feature(self) -> DeclRef | None:
        return None if self._feature is None else self._feature.ref()


# --------------------------------------------------------------------------------------
# Handles returned by registration
# --------------------------------------------------------------------------------------


class Ref:
    """Typed handle to one registered declaration."""

    __slots__ = ("_declaration",)

    def __init__(self, declaration: Declaration) -> None:
        self._declaration = declaration

    @property
    def kind(self) -> DeclarationKind:
        return self._declaration.kind

    @property
    def declaration(self) -> Declaration:
        return self._declaration

    def ref(self) -> DeclRef:
        return self._declaration.ref()

    def __repr__(self) -> str:
        return f"Ref({self.kind})"


class PortOwner:
    """Mixin for declarations and handles exposing ordered input/output ports."""

    def ref(self) -> DeclRef:
        raise NotImplementedError


class OperationPorts(PortOwner):
    def input(self, index: int) -> OperationPortRefState:
        return _operation_port(self.ref(), "input", index)

    def output(self, index: int) -> OperationPortRefState:
        return _operation_port(self.ref(), "output", index)


class OperationRef(Ref, OperationPorts):
    __slots__ = ()


class WorkflowRef(Ref):
    __slots__ = ()

    def input(self, index: int) -> WorkflowPortRefState:
        return WorkflowPortRefState(self.ref(), "input", _index(index))

    def output(self, index: int) -> WorkflowPortRefState:
        return WorkflowPortRefState(self.ref(), "output", _index(index))

    def step(self, name: str) -> WorkflowStepRefState:
        return WorkflowStepRefState(self.ref(), require_text(name, "workflow step"))


class SchemaRef(Ref):
    __slots__ = ()

    def field(self, name: str) -> SchemaFieldRefState:
        return SchemaFieldRefState(self.ref(), require_text(name, "schema field"))


class ViewRef(Ref):
    __slots__ = ()

    def context(self, name: str) -> ViewContextRefState:
        return ViewContextRefState(self.ref(), require_text(name, "view context"))


def _index(value: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise AuthoringError("port index must be a non-negative integer")
    return value


def _operation_port(ref: DeclRef, direction: PortDirection, index: int) -> OperationPortRefState:
    return OperationPortRefState(ref, direction, _index(index))


def make_ref(declaration: Declaration) -> Ref:
    if declaration.kind == "operation":
        return OperationRef(declaration)
    if declaration.kind == "workflow":
        return WorkflowRef(declaration)
    if declaration.kind == "schema":
        return SchemaRef(declaration)
    if declaration.kind == "view":
        return ViewRef(declaration)
    return Ref(declaration)


RefT = TypeVar("RefT", bound=Ref)
T = TypeVar("T")


class Refs(Mapping[str, RefT], Generic[RefT]):
    """Handles returned by one registration call; supports ``refs.Name`` and ``refs["Name"]``."""

    __slots__ = ("_values",)

    def __init__(self, values: Mapping[str, RefT]) -> None:
        self._values = dict(values)

    def __getattr__(self, name: str) -> RefT:
        try:
            return self._values[name]
        except KeyError:
            raise AttributeError(name) from None

    def __getitem__(self, name: str) -> RefT:
        return self._values[name]

    def __iter__(self) -> Iterator[str]:
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)

    def __or__(self, other: Refs[RefT]) -> Refs[RefT]:
        overlap = set(self._values) & set(other._values)
        if overlap:
            raise AuthoringError(f"duplicate handle names: {', '.join(sorted(overlap))}")
        return Refs({**self._values, **other._values})


Referable = Ref | Declaration


def as_decl_ref(
    value: Referable, expected: frozenset[str] | None = None, field: str = ""
) -> DeclRef:
    """Normalize a handle or declaration into a typed declaration reference."""

    ref = value.ref()
    if expected is not None and ref.kind not in expected:
        raise AuthoringError(
            f"{field or 'reference'} expected {' | '.join(sorted(expected))}, received {ref.kind}"
        )
    return ref


def merge_registrations(*maps: Mapping[str, T]) -> dict[str, T]:
    """Merge registration maps (for example one operation map per module). A name in two maps is an error,
    not a silent overwrite as a dict merge would be."""
    merged: dict[str, T] = {}
    for position, values in enumerate(maps, start=1):
        for name, value in values.items():
            if name in merged:
                raise AuthoringError(
                    f"duplicate registration name {name!r} (again in map {position})"
                )
            merged[name] = value
    return merged
