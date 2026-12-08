from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR, PolicyRef, SchemaField
from dryv.engine.modules.semantic.validation.common import (
    _child,
    _effective_field,
    _error,
    _registry_name,
    _require,
)
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def _required_projection_policy(field: SchemaField, purpose: str) -> PolicyRef | None:
    if field.policy is None:
        return None
    if purpose in {"read", "query"}:
        return field.policy.read
    if purpose in {"create", "edit"}:
        return field.policy.write
    return None


def validate_projection(
    ir: DryvIR,
    schema_name: str,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    schema = ir.schemas[schema_name]
    projection = schema.projection
    if projection is None:
        return []

    diagnostics: list[RuntimeIRDiagnostic] = []
    if schema.extends is not None:
        diagnostics.append(
            _error(
                "ir.projection.inheritance_forbidden",
                "projected schemas cannot extend another schema",
                _child(path, "extends"),
            )
        )
    if schema.abstract:
        diagnostics.append(
            _error(
                "ir.projection.abstract_forbidden",
                "projected schemas cannot be abstract",
                _child(path, "abstract"),
            )
        )
    if schema.facets is not None:
        diagnostics.append(
            _error(
                "ir.projection.facets_forbidden",
                "projected schemas cannot define storage facets",
                _child(path, "facets"),
            )
        )

    source_name = _registry_name(projection.source.ref, "schemas")
    source = None if source_name is None else ir.schemas.get(source_name)
    if source is None:
        diagnostics.append(
            _error(
                "ir.projection.source_unresolved",
                f"projection source {projection.source.ref!r} does not resolve",
                _child(path, "projection", "source"),
            )
        )
        return diagnostics
    assert source_name is not None
    if source.projection is not None:
        diagnostics.append(
            _error(
                "ir.projection.source_projected",
                "projection source must be an original non-projected schema",
                _child(path, "projection", "source"),
            )
        )

    declared_policies = {item.ref for item in projection.policies or []}
    for index, policy in enumerate(projection.policies or []):
        diagnostics.extend(
            _require(
                policy,
                ir.policies,
                registry_name="policies",
                kind="policy",
                code="ir.policy.unresolved_reference",
                path=_child(path, "projection", "policies", str(index)),
            )
        )

    for output_name, mapping in projection.fields.items():
        mapping_path = _child(path, "projection", "fields", output_name)
        if output_name in schema.fields:
            diagnostics.append(
                _error(
                    "ir.projection.local_shadow",
                    f"local field {output_name!r} collides with projected output",
                    _child(path, "fields", output_name),
                )
            )
        source_field = _effective_field(ir, source_name, mapping.source_field)
        if source_field is None:
            diagnostics.append(
                _error(
                    "ir.projection.field_unresolved",
                    f"projection source field {mapping.source_field!r} does not resolve",
                    _child(mapping_path, "from"),
                )
            )
            continue

        purpose = projection.purpose
        if purpose in {"create", "edit"} and (
            source_field.generated is not None
            or source_field.mutation in {"system", "context", "transition"}
            or source_field.related is not None
        ):
            diagnostics.append(
                _error(
                    "ir.projection.purpose_field_invalid",
                    f"{purpose} projection cannot include generated, system, context, transition or "
                    f"reverse-related field {mapping.source_field!r}",
                    mapping_path,
                )
            )
        if purpose == "edit" and source_field.mutation == "create-only":
            diagnostics.append(
                _error(
                    "ir.projection.purpose_field_invalid",
                    "edit projection cannot include create-only fields",
                    mapping_path,
                )
            )
        if purpose == "query" and source_field.query is None:
            diagnostics.append(
                _error(
                    "ir.projection.query_field_invalid",
                    "query projection fields must declare query capabilities",
                    mapping_path,
                )
            )

        required_policy = _required_projection_policy(source_field, purpose)
        if required_policy is not None and required_policy.ref not in declared_policies:
            diagnostics.append(
                _error(
                    "ir.projection.policy_missing",
                    f"projection must include required policy {required_policy.ref!r}",
                    _child(path, "projection", "policies"),
                )
            )

    return diagnostics
