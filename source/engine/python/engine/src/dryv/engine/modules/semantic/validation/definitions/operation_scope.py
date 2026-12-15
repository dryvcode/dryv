from __future__ import annotations

from collections.abc import Iterator

from pydantic import BaseModel

from dryv.engine.contracts.semantic import (
    DryvIR,
    Operation,
    ReferenceTypeExpression,
    TypeExpression,
    ValueRef,
)
from dryv.engine.contracts.semantic.behavior.persistence import PolicyAssignment
from dryv.engine.contracts.semantic.definitions.queries import Query, QueryRelation
from dryv.engine.contracts.semantic.definitions.schemas import SchemaOwner
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.contracts.semantic.foundation.refs import SchemaFieldRef
from dryv.engine.modules.semantic.operations import guaranteed_policies
from dryv.engine.modules.semantic.schemas import effective_field, effective_owner
from dryv.engine.modules.semantic.transactions import transaction_operations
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


def _touched_schemas(node: object) -> Iterator[str]:
    """Every schema a named query reads through columns and relations."""

    if isinstance(node, QueryRelation):
        yield node.field.ref.removeprefix("#/schemas/")
    if isinstance(node, SchemaFieldRef):
        yield node.ref.removeprefix("#/schemas/")
    if isinstance(node, BaseModel):
        for name in type(node).model_fields:
            yield from _touched_schemas(getattr(node, name))
    elif isinstance(node, list):
        for item in node:
            yield from _touched_schemas(item)
    elif isinstance(node, dict):
        for item in node.values():
            yield from _touched_schemas(item)


def _read_schemas(ir: DryvIR, query: Query) -> set[str]:
    schemas = {query.root.ref.removeprefix("#/schemas/"), *_touched_schemas(query)}
    for relation in _relations(query):
        field = effective_field(
            ir, relation.field.ref.removeprefix("#/schemas/"), relation.field.field
        )
        if field is not None and field.relation is not None:
            schemas.add(field.relation.target.ref.removeprefix("#/schemas/"))
    return schemas


def _relations(node: object) -> Iterator[QueryRelation]:
    if isinstance(node, QueryRelation):
        yield node
    elif isinstance(node, BaseModel):
        for name in type(node).model_fields:
            yield from _relations(getattr(node, name))
    elif isinstance(node, list):
        for item in node:
            yield from _relations(item)
    elif isinstance(node, dict):
        for item in node.values():
            yield from _relations(item)


def validate_ownership(ir: DryvIR, operation: Operation, path: str) -> list[RuntimeIRDiagnostic]:
    """An operation on owned records is limited to the caller's, or says it crosses owners."""

    diagnostics: list[RuntimeIRDiagnostic] = []

    def report(code: str, message: str, *segments: str) -> None:
        diagnostics.append(_error(code, message, _child(path, *segments)))

    across = {item.ref.removeprefix("#/schemas/") for item in operation.across or []}
    if across:
        if any(effective_owner(ir, name) is None for name in across):
            report("ir.operation.across_unowned", "across lists only owned schemas", "across")
        roles = {
            policy.role
            for ref in operation.access.required()
            if (policy := ir.policies.get(ref.removeprefix("#/policies/"))) is not None
        }
        if "authorization" not in roles:
            report(
                "ir.operation.across_requires_authorization",
                "crossing owners requires a policy with the authorization role",
                "across",
            )

    root: str | None = None
    others: set[str] = set()
    if operation.query is not None:
        query = ir.queries.get(operation.query.query.ref.removeprefix("#/queries/"))
        if isinstance(query, TransactionQuery):
            for called in transaction_operations(query):
                child = ir.operations.get(called.removeprefix("#/operations/"))
                if child is not None and _owned_targets(ir, child):
                    report(
                        "ir.operation.owned_transaction_unsupported",
                        f"transaction calls {called}, which works on owned records",
                        "query",
                    )
        elif query is not None:
            root = query.root.ref.removeprefix("#/schemas/")
            others = _read_schemas(ir, query) - {root}
    if operation.mutation is not None:
        root = operation.mutation.target.ref.removeprefix("#/schemas/")

    for name in sorted(others - across):
        if effective_owner(ir, name) is not None:
            report(
                "ir.operation.owned_relation_unsupported",
                f"reading owned {name} through a relation cannot be limited to its owner yet",
                "query",
            )

    if operation.query is None and operation.mutation is None:
        # Handwritten code: the schemas it takes and returns say which records it works on.
        for name in sorted(_declared_records(ir, operation) - across):
            declared = effective_owner(ir, name)
            if declared is not None and not _scoped_by(operation, name, declared):
                report(
                    "ir.operation.owner_scope_missing",
                    f"{name} is owned: scope {declared.field} by {declared.policy.ref}, "
                    "or list it in across",
                    "scope",
                )
        return diagnostics

    owner = None if root is None else effective_owner(ir, root)
    if owner is None or root is None:
        return diagnostics

    mutation = operation.mutation
    if (
        mutation is not None
        and mutation.kind in {"update", "soft-delete"}
        and any(item.field.field == owner.field for item in mutation.set)
    ):
        report(
            "ir.operation.owner_write",
            "an update cannot change who a record belongs to",
            "mutation",
            "set",
        )
    if root in across:
        return diagnostics

    if mutation is not None and mutation.kind == "create":
        if not any(
            item.field.field == owner.field
            and isinstance(item.value, PolicyAssignment)
            and item.value.policy == owner.policy
            and item.value.name == owner.name
            for item in mutation.set
        ):
            report(
                "ir.operation.owner_assignment_required",
                f"a create must fill {root}.{owner.field} from {owner.policy.ref}",
                "mutation",
                "set",
            )
        return diagnostics

    if not _scoped_by(operation, root, owner):
        report(
            "ir.operation.owner_scope_missing",
            f"{root} is owned: scope {owner.field} by {owner.policy.ref}, or list it in across",
            "scope",
        )
    return diagnostics


def _scoped_by(operation: Operation, schema_name: str, owner: SchemaOwner) -> bool:
    return any(
        binding.target.ref == f"#/schemas/{schema_name}"
        and binding.target.field == owner.field
        and binding.source.policy == owner.policy
        and binding.source.name == owner.name
        for binding in ([] if operation.scope is None else operation.scope.bindings)
    )


def _declared_records(ir: DryvIR, operation: Operation) -> set[str]:
    """The schemas an operation's input and output are, or are projected from."""

    values: list[ValueRef | None] = []
    if operation.input is not None:
        values.append(operation.input.schema_)
    if operation.output is not None:
        values.append(operation.output.value)
    names: set[str] = set()
    for value in values:
        if value is None or not value.ref.startswith("#/schemas/"):
            continue
        name = value.ref.removeprefix("#/schemas/")
        schema = ir.schemas.get(name)
        if schema is not None and schema.projection is not None:
            name = schema.projection.source.ref.removeprefix("#/schemas/")
        names.add(name)
    return names


def _owned_targets(ir: DryvIR, operation: Operation) -> bool:
    names: set[str] = set()
    if operation.query is not None:
        query = ir.queries.get(operation.query.query.ref.removeprefix("#/queries/"))
        if isinstance(query, Query):
            names |= _read_schemas(ir, query)
        elif query is not None:
            for called in transaction_operations(query):
                child = ir.operations.get(called.removeprefix("#/operations/"))
                if child is not None and child is not operation and _owned_targets(ir, child):
                    return True
    if operation.mutation is not None:
        names.add(operation.mutation.target.ref.removeprefix("#/schemas/"))
    return any(effective_owner(ir, name) is not None for name in names)


def validate_owner_declarations(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for name, schema in ir.schemas.items():
        for index, owner in enumerate(schema.owner or []):
            path = _child("#/schemas", name, "owner", str(index))
            target = effective_field(ir, name, owner.field)
            policy = ir.policies.get(owner.policy.ref.removeprefix("#/policies/"))
            provided = (
                None
                if policy is None or policy.context is None
                else (policy.context.provides or {}).get(owner.name)
            )
            expected = None if target is None else _field_type(ir, name, owner.field)
            if (
                target is None
                or target.kind != "property"
                or target.array is not None
                or target.optional
                or target.nullable
                or provided is None
                or expected is None
                or not _type_equal(
                    expected,
                    TypeExpression(root=ReferenceTypeExpression(ref=provided.ref)),
                )
            ):
                diagnostics.append(
                    _error(
                        "ir.schema.owner_invalid",
                        "an owner is a required scalar field filled by a policy value of its type",
                        path,
                    )
                )
    return diagnostics
