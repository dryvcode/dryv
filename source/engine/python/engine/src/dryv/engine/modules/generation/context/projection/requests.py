from __future__ import annotations

from dataclasses import dataclass, field

from dryv.engine.modules.generation.context.models import ContextFieldDefinition, ContextTypeRef
from dryv.engine.modules.generation.context.registry import CONTEXT_TYPE_BY_KEY
from dryv.engine.modules.generation.memo import ObjectMemo
from dryv.engine.modules.generation.templates.paths import ValidatedRequirements


@dataclass(frozen=True, slots=True)
class RequestedField:
    name: str
    collection: bool
    requested: bool
    subtree: bool
    children: tuple[RequestedField, ...]

    def child(self, name: str) -> RequestedField | None:
        return next((child for child in self.children if child.name == name), None)


@dataclass(frozen=True, slots=True)
class RequestedRoot:
    segments: tuple[str, ...]
    collection: bool
    context_type: ContextTypeRef
    requested: bool
    subtree: bool
    children: tuple[RequestedField, ...]

    @property
    def dotted(self) -> str:
        return ".".join(self.segments)

    def child(self, name: str) -> RequestedField | None:
        return next((child for child in self.children if child.name == name), None)


@dataclass(frozen=True, slots=True)
class ContextRequestTree:
    roots: tuple[RequestedRoot, ...]

    def root(self, *segments: str) -> RequestedRoot | None:
        return next((root for root in self.roots if root.segments == segments), None)


@dataclass(slots=True)
class _FieldBuilder:
    name: str
    collection: bool = False
    requested: bool = False
    subtree: bool = False
    children: list[_FieldBuilder] = field(default_factory=list)

    def child(self, name: str, *, collection: bool) -> _FieldBuilder:
        existing = next((child for child in self.children if child.name == name), None)
        if existing is not None:
            existing.collection = existing.collection or collection
            return existing
        created = _FieldBuilder(name=name, collection=collection)
        self.children.append(created)
        return created

    def freeze(self) -> RequestedField:
        return RequestedField(
            name=self.name,
            collection=self.collection,
            requested=self.requested,
            subtree=self.subtree,
            children=tuple(
                child.freeze() for child in sorted(self.children, key=lambda item: item.name)
            ),
        )


@dataclass(slots=True)
class _RootBuilder:
    segments: tuple[str, ...]
    context_type: ContextTypeRef
    collection: bool = False
    requested: bool = False
    subtree: bool = False
    children: list[_FieldBuilder] = field(default_factory=list)

    def child(self, name: str, *, collection: bool) -> _FieldBuilder:
        existing = next((child for child in self.children if child.name == name), None)
        if existing is not None:
            existing.collection = existing.collection or collection
            return existing
        created = _FieldBuilder(name=name, collection=collection)
        self.children.append(created)
        return created

    def freeze(self) -> RequestedRoot:
        return RequestedRoot(
            segments=self.segments,
            collection=self.collection,
            context_type=self.context_type,
            requested=self.requested,
            subtree=self.subtree,
            children=tuple(
                child.freeze() for child in sorted(self.children, key=lambda item: item.name)
            ),
        )


def compile_request_tree(requirements: ValidatedRequirements) -> ContextRequestTree:
    """The request tree of a requirement set, built once per set (both are frozen)."""
    return _compiled_tree(requirements)


def _compile_request_tree(requirements: ValidatedRequirements) -> ContextRequestTree:
    builders: list[_RootBuilder] = []

    for requirement in requirements.paths:
        root_names = tuple(segment.name for segment in requirement.root.segments)
        root = next((item for item in builders if item.segments == root_names), None)
        if root is None:
            root = _RootBuilder(
                segments=root_names,
                context_type=requirement.root_type,
                collection=requirement.root.segments[-1].collection,
            )
            builders.append(root)
        else:
            if root.context_type != requirement.root_type:
                raise ValueError(
                    f"context root {'.'.join(root_names)!r} resolved to inconsistent context types"
                )
            root.collection = root.collection or requirement.root.segments[-1].collection

        remaining = requirement.path.segments[len(requirement.root.segments) :]
        if not remaining:
            root.requested = True
            root.subtree = root.subtree or requirement.subtree
            continue

        current: _FieldBuilder | None = None
        for segment in remaining:
            current = (
                root.child(segment.name, collection=segment.collection)
                if current is None
                else current.child(segment.name, collection=segment.collection)
            )
        if current is None:
            raise RuntimeError("validated context requirement lost its terminal segment")
        current.requested = True
        current.subtree = current.subtree or requirement.subtree

    return ContextRequestTree(
        roots=tuple(
            builder.freeze() for builder in sorted(builders, key=lambda item: item.segments)
        )
    )


def context_fields(context_type: ContextTypeRef) -> tuple[ContextFieldDefinition, ...]:
    definition = CONTEXT_TYPE_BY_KEY[context_type.key]
    if definition.kind in {"variant-root", "recursive-root"}:
        merged: list[ContextFieldDefinition] = []
        for variant in definition.variants:
            for field_definition in context_fields(variant):
                if all(existing.name != field_definition.name for existing in merged):
                    merged.append(field_definition)
        return tuple(sorted(merged, key=lambda item: item.name))
    return definition.fields


def context_field(
    context_type: ContextTypeRef,
    name: str,
) -> ContextFieldDefinition:
    matches = tuple(field for field in context_fields(context_type) if field.name == name)
    if not matches:
        raise ValueError(f"context type {context_type.key!r} has no field {name!r}")
    first = matches[0]
    if any(
        (
            item.cardinality != first.cardinality
            or item.targets != first.targets
            or item.reference_boundary != first.reference_boundary
        )
        for item in matches[1:]
    ):
        raise ValueError(f"context type {context_type.key!r} has ambiguous variant field {name!r}")
    return first


def _expanded_fields(
    context_type: ContextTypeRef,
    *,
    seen: tuple[str, ...],
) -> tuple[RequestedField, ...]:
    if context_type.key in seen:
        return ()
    next_seen = (*seen, context_type.key)
    result: list[RequestedField] = []
    for definition in context_fields(context_type):
        children: tuple[RequestedField, ...] = ()
        # A recursive type is a finite value tree. Defer each child to its
        # concrete variant, without following references to other declarations.
        recursive = definition.reference_boundary != "full-context" and any(
            CONTEXT_TYPE_BY_KEY[target.key].kind == "recursive-root"
            for target in definition.targets
        )
        if definition.targets and not recursive and definition.reference_boundary != "full-context":
            nested: list[RequestedField] = []
            for target in definition.targets:
                for child in _expanded_fields(target, seen=next_seen):
                    existing = next(
                        (item for item in nested if item.name == child.name),
                        None,
                    )
                    if existing is None:
                        nested.append(child)
            children = tuple(sorted(nested, key=lambda item: item.name))
        result.append(
            RequestedField(
                name=definition.name,
                collection=definition.cardinality == "collection",
                requested=True,
                subtree=recursive,
                children=children,
            )
        )
    return tuple(result)


def _merge_requested_fields(
    explicit: tuple[RequestedField, ...],
    expanded: tuple[RequestedField, ...],
) -> tuple[RequestedField, ...]:
    result: list[RequestedField] = list(expanded)
    for requested_field in explicit:
        existing_index = next(
            (index for index, item in enumerate(result) if item.name == requested_field.name),
            None,
        )
        if existing_index is None:
            result.append(requested_field)
            continue
        existing = result[existing_index]
        result[existing_index] = RequestedField(
            name=requested_field.name,
            collection=existing.collection or requested_field.collection,
            requested=existing.requested or requested_field.requested,
            subtree=existing.subtree or requested_field.subtree,
            children=_merge_requested_fields(existing.children, requested_field.children),
        )
    return tuple(sorted(result, key=lambda item: item.name))


def requested_children(
    request: RequestedField | RequestedRoot,
    context_type: ContextTypeRef,
) -> tuple[RequestedField, ...]:
    if not request.subtree:
        return request.children
    return _merge_requested_fields(
        request.children,
        _expanded_fields(context_type, seen=()),
    )


_compiled_tree = ObjectMemo(_compile_request_tree)
