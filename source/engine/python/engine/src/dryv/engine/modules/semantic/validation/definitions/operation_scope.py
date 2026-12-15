from __future__ import annotations

from dryv.engine.contracts.semantic import (
    DryvIR,
    Operation,
    ReferenceTypeExpression,
    TypeExpression,
)
from dryv.engine.modules.semantic.operations import guaranteed_policies
from dryv.engine.modules.semantic.schemas import effective_field
from dryv.engine.modules.semantic.validation.common import (
    _child,
    _error,
    _field_type,
    _registry_name,
    _type_equal,
    _validate_value_ref,
)
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

_SCOPED_ROLES = frozenset({"detail", "list", "search", "update", "delete"})


def validate_operation_scope(
    ir: DryvIR,
    operation: Operation,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    scope = operation.scope
    if scope is None:
        return []

    diagnostics: list[RuntimeIRDiagnostic] = []
    if operation.role not in _SCOPED_ROLES and not (
        operation.mutation is not None
        and operation.mutation.kind == "create"
        and operation.role == "create"
    ):
        diagnostics.append(
            _error(
                "ir.operation.scope_role_invalid",
                "operation scope requires a read, update, delete, or bound create role",
                _child(path, "role"),
            )
        )

    attached_policies = guaranteed_policies(ir, operation)
    seen_targets: set[tuple[str, str]] = set()
    for index, binding in enumerate(scope.bindings):
        binding_path = _child(path, "scope", "bindings", str(index))
        target_path = _child(binding_path, "target")
        target_name = _registry_name(binding.target.ref, "schemas")
        schema = None if target_name is None else ir.schemas.get(target_name)
        if schema is None or target_name is None:
            diagnostics.append(
                _error(
                    "ir.operation.scope_target_schema_unresolved",
                    f"scope target Schema {binding.target.ref!r} does not resolve",
                    _child(target_path, "$ref"),
                )
            )
            target_type = None
        else:
            storage = None if schema.facets is None else schema.facets.storage
            if storage is None or storage.kind != "persistent":
                diagnostics.append(
                    _error(
                        "ir.operation.scope_target_not_persistent",
                        "operation scope target must belong to a persistent Schema",
                        _child(target_path, "$ref"),
                    )
                )
            target_field = effective_field(ir, target_name, binding.target.field)
            if target_field is None:
                diagnostics.append(
                    _error(
                        "ir.operation.scope_target_field_unresolved",
                        f"scope target field {binding.target.field!r} does not resolve on "
                        f"Schema {binding.target.ref!r}",
                        _child(target_path, "field"),
                    )
                )
                target_type = None
            elif target_field.kind != "property" or target_field.array is not None:
                diagnostics.append(
                    _error(
                        "ir.operation.scope_target_type_unsupported",
                        "operation scope target must be a scalar property field",
                        _child(target_path, "field"),
                    )
                )
                target_type = None
            else:
                target_type = _field_type(ir, target_name, binding.target.field)
                if target_type is None:
                    diagnostics.append(
                        _error(
                            "ir.operation.scope_target_type_unsupported",
                            "operation scope target must have a statically known value type",
                            _child(target_path, "field"),
                        )
                    )

        target_identity = (binding.target.ref, binding.target.field)
        if target_identity in seen_targets:
            diagnostics.append(
                _error(
                    "ir.operation.scope_target_duplicate",
                    "an operation scope may bind each persisted field only once",
                    target_path,
                )
            )
        seen_targets.add(target_identity)

        source_path = _child(binding_path, "source")
        policy_ref = binding.source.policy
        if policy_ref.ref not in attached_policies:
            diagnostics.append(
                _error(
                    "ir.operation.scope_policy_not_attached",
                    "scope source Policy must be listed in operation access policies",
                    _child(source_path, "policy"),
                )
            )
        policy_name = _registry_name(policy_ref.ref, "policies")
        policy = None if policy_name is None else ir.policies.get(policy_name)
        if policy is None:
            diagnostics.append(
                _error(
                    "ir.operation.scope_policy_unresolved",
                    f"scope source Policy {policy_ref.ref!r} does not resolve",
                    _child(source_path, "policy", "$ref"),
                )
            )
            continue

        provided = (
            None
            if policy.context is None or policy.context.provides is None
            else policy.context.provides.get(binding.source.name)
        )
        if provided is None:
            diagnostics.append(
                _error(
                    "ir.operation.scope_value_unprovided",
                    f"Policy {policy_ref.ref!r} does not provide context value "
                    f"{binding.source.name!r}",
                    _child(source_path, "name"),
                )
            )
            continue

        value_path = _child(source_path, "value")
        value_diagnostics = _validate_value_ref(ir, provided, value_path)
        diagnostics.extend(value_diagnostics)
        if not value_diagnostics and target_type is not None:
            provided_type = TypeExpression(root=ReferenceTypeExpression(ref=provided.ref))
            if not _type_equal(target_type, provided_type):
                diagnostics.append(
                    _error(
                        "ir.operation.scope_value_type_mismatch",
                        "Policy-provided scope value must have the same type as the "
                        "persisted target field",
                        value_path,
                    )
                )

    return diagnostics
