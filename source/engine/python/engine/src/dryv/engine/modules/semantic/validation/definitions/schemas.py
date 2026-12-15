from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.examples import invariant_violations
from dryv.engine.modules.semantic.storage_views import validate_storage_view
from dryv.engine.modules.semantic.validation.common import (
    _child,
    _effective_field_names,
    _error,
    _matches,
    _registry_name,
    _require,
    _validate_field_default,
    _validate_field_reference,
    _validate_group_reference,
)
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .schema_fields import (
    cascade_cycle_nodes,
    validate_effective_field_ref,
    validate_field_query,
    validate_field_sources,
    validate_related,
    validate_relation,
)
from .schema_projection import validate_projection
from .schema_storage import validate_storage
from .values import _reference_expression


def _schema_parent_chain(ir: DryvIR, name: str) -> tuple[str, ...] | None:
    seen: list[str] = []
    current = name
    while True:
        schema = ir.schemas.get(current)
        if schema is None or schema.extends is None:
            return tuple(seen)
        parent = _registry_name(schema.extends.ref, "schemas")
        if parent is None or parent not in ir.schemas:
            return None
        if parent == name or parent in seen:
            return (*seen, parent)
        seen.append(parent)
        current = parent


def _validate_parent(
    ir: DryvIR,
    schema_name: str,
    path: str,
) -> tuple[list[RuntimeIRDiagnostic], set[str]]:
    schema = ir.schemas[schema_name]
    diagnostics: list[RuntimeIRDiagnostic] = []
    inherited_names: set[str] = set()
    if schema.extends is None:
        return diagnostics, inherited_names

    parent_name = _registry_name(schema.extends.ref, "schemas")
    if parent_name is None or parent_name not in ir.schemas:
        diagnostics.append(
            _error(
                "ir.schema.unresolved_parent",
                f"schema parent {schema.extends.ref!r} does not resolve",
                _child(path, "extends"),
            )
        )
        return diagnostics, inherited_names

    inherited_names = _effective_field_names(ir, parent_name)
    return diagnostics, inherited_names


def _validate_local_fields(
    ir: DryvIR,
    schema_name: str,
    inherited_names: set[str],
    path: str,
) -> list[RuntimeIRDiagnostic]:
    schema = ir.schemas[schema_name]
    diagnostics: list[RuntimeIRDiagnostic] = []

    for field_name, field in schema.fields.items():
        field_path = _child(path, "fields", field_name)
        diagnostics.extend(_validate_field_reference(ir, field, field_path))
        if field_name in inherited_names:
            diagnostics.append(
                _error(
                    "ir.schema.inherited_field_redefinition",
                    f"field {field_name!r} is inherited and must not be repeated on the child schema",
                    field_path,
                )
            )

        diagnostics.extend(_validate_field_default(ir, schema_name, field_name, field, field_path))
        if field.query is not None:
            diagnostics.extend(
                validate_field_query(ir, field, field.query, _child(field_path, "query"))
            )
        if field.policy is not None:
            for policy_name in ("read", "write"):
                ref = getattr(field.policy, policy_name)
                if ref is not None:
                    diagnostics.extend(
                        _require(
                            ref,
                            ir.policies,
                            registry_name="policies",
                            kind="policy",
                            code="ir.policy.unresolved_reference",
                            path=_child(field_path, "policy", policy_name),
                        )
                    )

        diagnostics.extend(
            validate_relation(
                ir,
                schema_name,
                field_name,
                field,
                _child(field_path, "relation"),
            )
        )
        if field.copied_from is not None:
            origin_path = _child(field_path, "copied_from")
            found, origin = validate_effective_field_ref(ir, field.copied_from, origin_path)
            diagnostics.extend(found)
            if origin is not None and origin[2].ref != field.ref:
                diagnostics.append(
                    _error(
                        "ir.schema.copied_field_mismatch",
                        "a copied field must keep the value of the field it was copied from",
                        origin_path,
                    )
                )
        diagnostics.extend(validate_related(ir, schema_name, field, _child(field_path, "related")))
        diagnostics.extend(
            validate_field_sources(
                ir,
                schema_name,
                field_name,
                field,
                _child(field_path, "sources"),
            )
        )

    return diagnostics


def _validate_examples(
    ir: DryvIR,
    schema_name: str,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    schema = ir.schemas[schema_name]
    expression = _reference_expression(f"#/schemas/{schema_name}")
    diagnostics: list[RuntimeIRDiagnostic] = []
    for index, example in enumerate(schema.examples or []):
        if not _matches(ir, expression, example):
            diagnostics.append(
                _error(
                    "ir.example.type_mismatch",
                    "schema example does not conform to the effective schema",
                    _child(path, "examples", str(index)),
                )
            )
        elif isinstance(example.root, dict):
            broken = invariant_violations(ir, schema_name, example.root)
            if broken:
                diagnostics.append(
                    _error(
                        "ir.example.invariant_violated",
                        f"schema example breaks invariant {', '.join(sorted(broken))}",
                        _child(path, "examples", str(index)),
                    )
                )
    return diagnostics


def _validate_schemas(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    delete_cycles = cascade_cycle_nodes(ir, "on_delete")
    update_cycles = cascade_cycle_nodes(ir, "on_update")

    for schema_name, schema in ir.schemas.items():
        path = _child("#/schemas", schema_name)
        diagnostics.extend(_validate_group_reference(ir, schema.group, _child(path, "group")))

        parent_diagnostics, inherited_names = _validate_parent(ir, schema_name, path)
        diagnostics.extend(parent_diagnostics)

        chain = _schema_parent_chain(ir, schema_name)
        if chain is not None and schema_name in chain:
            diagnostics.append(
                _error(
                    "ir.schema.inheritance_cycle",
                    "schema inheritance contains a cycle",
                    _child(path, "extends"),
                )
            )

        diagnostics.extend(validate_projection(ir, schema_name, path))
        diagnostics.extend(_validate_local_fields(ir, schema_name, inherited_names, path))

        if schema_name in delete_cycles:
            diagnostics.append(
                _error(
                    "ir.relation.delete_cascade_cycle",
                    "relation delete cascades contain a cycle",
                    path,
                )
            )
        if schema_name in update_cycles:
            diagnostics.append(
                _error(
                    "ir.relation.update_cascade_cycle",
                    "relation update cascades contain a cycle",
                    path,
                )
            )

        diagnostics.extend(validate_storage(ir, schema_name, path))
        try:
            from dryv.engine.modules.semantic.storage_hooks import validate_storage_hooks

            validate_storage_hooks(ir, schema_name)
        except (ValueError, KeyError) as error:
            diagnostics.append(
                _error(
                    "ir.schema.hook_invalid", str(error), _child(path, "facets", "storage", "hooks")
                )
            )
        for view_name, view in (schema.views or {}).items():
            try:
                validate_storage_view(ir, schema_name, view_name, view)
            except ValueError as exc:
                diagnostics.append(
                    _error("ir.schema.view_invalid", str(exc), _child(path, "views", view_name))
                )
        diagnostics.extend(_validate_examples(ir, schema_name, path))

    return diagnostics
