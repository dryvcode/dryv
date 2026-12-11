"""Context discovery built only from the registries requirement validation uses."""

from __future__ import annotations

from dryv.engine.contracts.engine.context import (
    ContextCatalog,
    ContextFieldInfo,
    ContextPathError,
    ContextPathInfo,
    ContextPathResult,
    ContextRootInfo,
    ContextTypeInfo,
)

from .models import ContextFieldDefinition, ContextTypeRef
from .registry import CONTEXT_TYPE_BY_KEY, CONTEXT_TYPES, METADATA_ROOTS, SUBJECT_CONTEXTS


def _field(field: ContextFieldDefinition) -> ContextFieldInfo:
    return ContextFieldInfo(
        name=field.name,
        cardinality=field.cardinality,
        required=field.required,
        ordering=field.ordering,
        source=field.source,
        provider=field.provider,
        composition=field.composition,
        targets=[target.key for target in field.targets],
    )


def _roots() -> list[ContextRootInfo]:
    roots = [
        ContextRootInfo(
            path=item.root.dotted,
            kind="metadata",
            context_type=item.context_type.key,
            availability=list(item.availability),
        )
        for item in METADATA_ROOTS
    ]
    for subject in SUBJECT_CONTEXTS:
        roots.append(
            ContextRootInfo(
                path=subject.singular_root.dotted,
                kind="subject",
                context_type=subject.context_type.key,
                subject=subject.subject,
                availability=["each"],
            )
        )
        roots.append(
            ContextRootInfo(
                path=subject.plural_root.dotted,
                kind="subject",
                context_type=subject.context_type.key,
                collection=True,
                subject=subject.subject,
                availability=[scope for scope in subject.allowed_scopes if scope != "each"],
            )
        )
    return sorted(roots, key=lambda item: (item.path, item.collection))


def context_catalog() -> ContextCatalog:
    return ContextCatalog(
        roots=_roots(),
        types=[
            ContextTypeInfo(
                key=definition.key,
                kind=definition.kind,
                source=definition.source,
                provider=definition.provider,
                fields=[_field(field) for field in definition.fields],
                variants=[variant.key for variant in definition.variants],
                named_map_key_policy=definition.named_map_key_policy,
            )
            for definition in sorted(CONTEXT_TYPES, key=lambda item: item.key)
        ],
    )


def _fields(target: ContextTypeRef) -> tuple[ContextFieldDefinition, ...]:
    definition = CONTEXT_TYPE_BY_KEY[target.key]
    if definition.variants:
        return tuple(field for variant in definition.variants for field in _fields(variant))
    return definition.fields


def _error(code: str, path: str, message: str) -> ContextPathResult:
    return ContextPathResult(
        error=ContextPathError.model_validate({"code": code, "path": path, "message": message})
    )


def context_path(path: str) -> ContextPathResult:
    """Resolve a canonical context path such as `schema.fields[].value.is.boolean`."""

    text = path.strip()
    if not text:
        return _error("context.path.empty", path, "the path is empty")
    segments = [(part.removesuffix("[]"), part.endswith("[]")) for part in text.split(".")]
    names = tuple(name for name, _ in segments)
    root = next(
        (
            item
            for item in sorted(_roots(), key=lambda root: -len(root.path.split(".")))
            if names[: len(item.path.split("."))] == tuple(item.path.split("."))
        ),
        None,
    )
    if root is None:
        return _error("context.root.unknown", text, f"no context root starts {text!r}")
    depth = len(root.path.split("."))
    last_root_segment = segments[depth - 1]
    if last_root_segment[1] and not root.collection:
        return _error("context.path.collection_invalid", text, f"{root.path} is not a collection")
    if root.collection and not last_root_segment[1] and depth < len(segments):
        return _error(
            "context.path.collection_invalid", text, f"traverse {root.path} items as {root.path}[]"
        )

    targets: tuple[ContextTypeRef, ...] = (ContextTypeRef(root.context_type),)
    field: ContextFieldInfo | None = None
    for index, (name, collection) in enumerate(segments[depth:], start=depth):
        if any(CONTEXT_TYPE_BY_KEY[target.key].kind == "named-map" for target in targets):
            if index != len(segments) - 1:
                return _error("context.path.named_map_key", text, "named map values are scalars")
            return ContextPathResult(
                info=ContextPathInfo(path=text, root=root, field=field, named_map_key=True)
            )
        definition = next(
            (item for target in targets for item in _fields(target) if item.name == name), None
        )
        if definition is None:
            return _error(
                "context.path.field_unknown",
                text,
                f"{name!r} is not a field of {', '.join(t.key for t in targets)}",
            )
        is_collection = definition.cardinality == "collection"
        last = index == len(segments) - 1
        if collection and not is_collection:
            return _error("context.path.collection_invalid", text, f"{name} is not a collection")
        if is_collection and not collection and not last:
            return _error(
                "context.path.collection_invalid", text, f"traverse {name} items as {name}[]"
            )
        field = _field(definition)
        targets = tuple(dict.fromkeys(definition.targets))
    return ContextPathResult(
        info=ContextPathInfo(
            path=text, root=root, field=field, targets=[target.key for target in targets]
        )
    )
