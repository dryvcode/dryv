from __future__ import annotations

from collections.abc import Iterator

from pydantic import BaseModel

from dryv.engine.contracts.semantic import (
    DryvIR,
    NullableTypeExpression,
    Operation,
    OperationScopeBinding,
    ReferenceTypeExpression,
    TypeExpression,
    ValueRef,
)
from dryv.engine.contracts.semantic.behavior.persistence import (
    LiteralAssignment,
    PolicyAssignment,
)
from dryv.engine.contracts.semantic.definitions.queries import Query, QueryRelation
from dryv.engine.contracts.semantic.definitions.schemas import SchemaOwner
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.modules.semantic.operations import guaranteed_policies
from dryv.engine.modules.semantic.query_paths import resolve_query_path
from dryv.engine.modules.semantic.schemas import (
    OwnerPath,
    effective_field,
    effective_owners,
    owner_path,
)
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
    if sum(binding.any_of is True for binding in scope.bindings) == 1:
        diagnostics.append(
            _error(
                "ir.operation.scope_alternative_invalid",
                "any_of needs at least two bindings",
                _child(path, "scope", "bindings"),
            )
        )
    seen_targets: set[tuple[str, str, str]] = set()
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
                if (
                    binding.any_of
                    and target_type is not None
                    and isinstance(target_type.root, NullableTypeExpression)
                ):
                    # One of two owners is null on each record; only the set one matches.
                    target_type = target_type.root.value
                if target_type is None:
                    diagnostics.append(
                        _error(
                            "ir.operation.scope_target_type_unsupported",
                            "operation scope target must have a statically known value type",
                            _child(target_path, "field"),
                        )
                    )

        if binding.through and target_name is not None:
            try:
                end = resolve_query_path(
                    ir, binding.root_ref().removeprefix("#/schemas/"), binding.through
                )
            except ValueError:
                end = None
            if end is None or end.schema != target_name or end.many or end.nullable:
                diagnostics.append(
                    _error(
                        "ir.operation.scope_path_invalid",
                        "a scope path follows required to-one relations to the target schema",
                        _child(binding_path, "through"),
                    )
                )

        target_identity = (binding.root_ref(), binding.target.ref, binding.target.field)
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
        # An alternative's policy may be one side of an either group: it only has a value to
        # match when it passed.
        attached = (
            {item.ref for item in operation.access.policy_refs()}
            if binding.any_of
            else attached_policies
        )
        if policy_ref.ref not in attached:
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


def _entered_owned(ir: DryvIR, query: Query) -> Iterator[str]:
    """Owned schemas a query reaches by a relation that does not stay with the same owner.

    Following the relation a record is owned through, in either direction, keeps the owner.
    """

    for relation in _relations(query):
        child = relation.field.ref.removeprefix("#/schemas/")
        field = effective_field(ir, child, relation.field.field)
        if field is None or field.relation is None:
            continue
        declared = effective_owners(ir, child)
        if any(item.policy is None and item.field == relation.field.field for item in declared):
            continue
        entered = (
            field.relation.target.ref.removeprefix("#/schemas/")
            if relation.direction == "forward"
            else child
        )
        if effective_owners(ir, entered):
            yield entered


def validate_ownership(ir: DryvIR, operation: Operation, path: str) -> list[RuntimeIRDiagnostic]:
    """An operation on owned records is limited to the caller's, or says it crosses owners."""

    diagnostics: list[RuntimeIRDiagnostic] = []

    def report(code: str, message: str, *segments: str) -> None:
        diagnostics.append(_error(code, message, _child(path, *segments)))

    across = {item.ref.removeprefix("#/schemas/") for item in operation.across or []}
    if across:
        if any(not effective_owners(ir, name) for name in across):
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
    entered: set[str] = set()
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
            entered = set(_entered_owned(ir, query))
    mutation = operation.mutation
    if mutation is not None:
        root = mutation.target.ref.removeprefix("#/schemas/")

    for name in sorted(entered - across):
        report(
            "ir.operation.owned_relation_unscoped",
            f"owned {name} is reached by a relation that does not keep the record's owner",
            "query",
        )

    if operation.query is None and mutation is None:
        # Handwritten code: the schemas it takes and returns say which records it works on.
        for name in sorted(_declared_records(ir, operation) - across):
            declared = owner_path(ir, name)
            if declared is not None and not _scoped_by(operation, declared):
                report(
                    "ir.operation.owner_scope_missing",
                    f"{name} is owned: scope it by its declared owner, or list it in across",
                    "scope",
                )
        return diagnostics

    if root is None:
        return diagnostics
    declared_owners = effective_owners(ir, root)
    owner_fields = {item.field for item in declared_owners}
    if mutation is not None:
        # A link to another owner's record would hand it to this one.
        for item in mutation.set:
            field = effective_field(ir, root, item.field.field)
            if field is None or field.relation is None:
                continue
            target = field.relation.target.ref.removeprefix("#/schemas/")
            if (
                item.field.field not in owner_fields
                and effective_owners(ir, target)
                and target not in across
            ):
                report(
                    "ir.operation.owned_reference_unchecked",
                    f"{item.field.field} links to owned {target}, whose owner is not checked",
                    "mutation",
                    "set",
                )

    path_to_owner = owner_path(ir, root)
    if path_to_owner is None:
        return diagnostics

    if (
        mutation is not None
        and mutation.kind in {"update", "soft-delete"}
        and any(item.field.field in owner_fields for item in mutation.set)
    ):
        report(
            "ir.operation.owner_write",
            "an update cannot change who a record belongs to",
            "mutation",
            "set",
        )
    if root in across:
        return diagnostics

    creating = mutation is not None and mutation.kind == "create"
    if creating and not path_to_owner.through:
        assert mutation is not None
        assigned = [
            item
            for item in mutation.set
            if item.field.field in owner_fields
            and not (isinstance(item.value, LiteralAssignment) and item.value.value.root is None)
        ]
        if len(assigned) != 1 or not any(
            assigned[0].field.field == owner.field
            and isinstance(assigned[0].value, PolicyAssignment)
            and assigned[0].value.policy == owner.policy
            and assigned[0].value.name == owner.name
            for owner in path_to_owner.owners
        ):
            report(
                "ir.operation.owner_assignment_required",
                f"a create must fill exactly one owner of {root} from its owner policy",
                "mutation",
                "set",
            )
        return diagnostics

    if creating and mutation is not None and mutation.missing is None:
        report(
            "ir.operation.owner_missing_failure_required",
            "a create under an owned parent declares the failure for a parent that is not there",
            "mutation",
            "missing",
        )
    if not _scoped_by(operation, path_to_owner):
        report(
            "ir.operation.owner_scope_missing",
            f"{root} is owned: scope it by its declared owner, or list it in across",
            "scope",
        )
    return diagnostics


def _scoped_by(operation: Operation, path: OwnerPath) -> bool:
    """Every declared owner is scoped, and nothing else widens the alternatives."""

    bindings = [] if operation.scope is None else operation.scope.bindings
    alternative = len(path.owners) > 1

    def matches(binding: OperationScopeBinding, owner: SchemaOwner) -> bool:
        return (
            binding.target.ref == f"#/schemas/{path.schema}"
            and binding.target.field == owner.field
            and binding.source.policy == owner.policy
            and binding.source.name == owner.name
            and (binding.through or []) == path.through
            and (binding.any_of is True) == alternative
        )

    return all(
        any(matches(binding, owner) for binding in bindings) for owner in path.owners
    ) and all(
        any(matches(binding, owner) for owner in path.owners)
        for binding in bindings
        if binding.any_of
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
            names |= {query.root.ref.removeprefix("#/schemas/"), *_entered_owned(ir, query)}
        elif query is not None:
            for called in transaction_operations(query):
                child = ir.operations.get(called.removeprefix("#/operations/"))
                if child is not None and child is not operation and _owned_targets(ir, child):
                    return True
    if operation.mutation is not None:
        names.add(operation.mutation.target.ref.removeprefix("#/schemas/"))
    return any(effective_owners(ir, name) for name in names)


def validate_owner_declarations(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for name, schema in ir.schemas.items():
        owners = schema.owner or []
        alternative = len(owners) > 1
        if alternative and (
            len({item.field for item in owners}) != len(owners)
            or any(item.policy is None for item in owners)
        ):
            diagnostics.append(
                _error(
                    "ir.schema.owner_invalid",
                    "alternative owners are two different fields, each filled by a policy value",
                    _child("#/schemas", name, "owner"),
                )
            )
        for index, owner in enumerate(schema.owner or []):
            path = _child("#/schemas", name, "owner", str(index))
            target = effective_field(ir, name, owner.field)
            if owner.policy is None:
                if (
                    target is None
                    or target.relation is None
                    or target.relation.enforcement != "foreign-key"
                    or target.relation.cardinality not in {"many-to-one", "one-to-one"}
                    or target.optional
                    or target.nullable
                    or owner_path(ir, name) is None
                ):
                    diagnostics.append(
                        _error(
                            "ir.schema.owner_invalid",
                            "an owner relation is a required to-one foreign key to an owned schema",
                            path,
                        )
                    )
                continue
            policy = ir.policies.get(owner.policy.ref.removeprefix("#/policies/"))
            provided = (
                None
                if policy is None or policy.context is None or owner.name is None
                else (policy.context.provides or {}).get(owner.name)
            )
            expected = None if target is None else _field_type(ir, name, owner.field)
            if expected is not None and isinstance(expected.root, NullableTypeExpression):
                expected = expected.root.value
            if (
                target is None
                or target.kind != "property"
                or target.array is not None
                or target.optional
                # Exactly one of two alternative owners is set, so both can be null.
                or bool(target.nullable) != alternative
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
                        "an owner is a scalar field filled by a policy value of its type; it is "
                        "required when single and nullable when one of two",
                        path,
                    )
                )
    return diagnostics
