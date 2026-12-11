from __future__ import annotations

from dryv.engine.contracts.semantic import (
    DryvIR,
    ReferenceTypeExpression,
    TypeExpression,
    ValueRef,
    ViewContextRef,
)

from .refs import _registry_name
from .schema import _effective_field, _effective_field_names, _field_expression


def _value_ref_type(reference: ValueRef) -> TypeExpression:
    return TypeExpression(root=ReferenceTypeExpression(ref=reference.ref))


def _resolve_value_path_type(
    ir: DryvIR,
    reference: ValueRef,
    path: list[str],
) -> TypeExpression | None:
    return _resolve_ref_path_type(ir, reference.ref, path)


def _resolve_ref_path_type(
    ir: DryvIR,
    reference: str,
    path: list[str],
) -> TypeExpression | None:
    if not path:
        return TypeExpression(root=ReferenceTypeExpression(ref=reference))

    schema_name = _registry_name(reference, "schemas")
    if schema_name is not None:
        schema_field = _effective_field(ir, schema_name, path[0])
        if (
            schema_field is None
            or schema_field.kind in {"unknown", "dynamic", "geometry"}
            or schema_field.ref is None
        ):
            return None
        if len(path) == 1:
            return _field_expression(schema_field)
        if schema_field.array is not None:
            return None
        return _resolve_ref_path_type(ir, schema_field.ref, path[1:])

    composite_name = _registry_name(reference, "properties/composites")
    if composite_name is not None:
        composite = ir.properties.composites.get(composite_name)
        if composite is None:
            return None
        composite_field = composite.fields.get(path[0])
        if (
            composite_field is None
            or composite_field.kind in {"unknown", "dynamic", "geometry"}
            or composite_field.ref is None
        ):
            return None
        if len(path) == 1:
            return _field_expression(composite_field)
        if composite_field.array is not None:
            return None
        return _resolve_ref_path_type(ir, composite_field.ref, path[1:])

    return None


def _resolve_view_context(ir: DryvIR, reference: ViewContextRef) -> ValueRef | None:
    view_name = _registry_name(reference.ref, "views")
    if view_name is None:
        return None
    view = ir.views.get(view_name)
    if view is None:
        return None
    return view.context.get(reference.context)


def _required_value_paths(ir: DryvIR, reference: ValueRef) -> set[tuple[str, ...]]:
    return _required_ref_paths(ir, reference.ref, (), frozenset())


def _required_ref_paths(
    ir: DryvIR,
    reference: str,
    prefix: tuple[str, ...],
    active: frozenset[str],
) -> set[tuple[str, ...]]:
    if reference in active:
        return {prefix} if prefix else set()

    schema_name = _registry_name(reference, "schemas")
    if schema_name is not None:
        schema_paths: set[tuple[str, ...]] = set()
        for field_name in sorted(_effective_field_names(ir, schema_name)):
            schema_field = _effective_field(ir, schema_name, field_name)
            if schema_field is None or schema_field.optional:
                continue
            field_path = (*prefix, field_name)
            if (
                schema_field.ref is not None
                and schema_field.kind in {"property", "schema"}
                and schema_field.array is None
            ):
                nested = _required_ref_paths(
                    ir,
                    schema_field.ref,
                    field_path,
                    active | {reference},
                )
                if nested:
                    schema_paths |= nested
                    continue
            schema_paths.add(field_path)
        return schema_paths

    composite_name = _registry_name(reference, "properties/composites")
    if composite_name is not None:
        composite = ir.properties.composites.get(composite_name)
        if composite is None:
            return set()
        composite_paths: set[tuple[str, ...]] = set()
        for field_name in sorted(composite.fields):
            composite_field = composite.fields[field_name]
            if composite_field.optional:
                continue
            field_path = (*prefix, field_name)
            if (
                composite_field.ref is not None
                and composite_field.kind in {"property", "schema"}
                and composite_field.array is None
            ):
                nested = _required_ref_paths(
                    ir,
                    composite_field.ref,
                    field_path,
                    active | {reference},
                )
                if nested:
                    composite_paths |= nested
                    continue
            composite_paths.add(field_path)
        return composite_paths

    return {prefix} if prefix else set()


def _paths_overlap(left: tuple[str, ...], right: tuple[str, ...]) -> bool:
    shortest = min(len(left), len(right))
    return left[:shortest] == right[:shortest]


def _path_is_covered(required: tuple[str, ...], supplied: set[tuple[str, ...]]) -> bool:
    return any(len(path) <= len(required) and required[: len(path)] == path for path in supplied)
