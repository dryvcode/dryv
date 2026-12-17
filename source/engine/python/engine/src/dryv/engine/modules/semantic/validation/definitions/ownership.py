from __future__ import annotations

from collections.abc import Iterator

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
    InputAssignment,
    LiteralAssignment,
    PolicyAssignment,
)
from dryv.engine.contracts.semantic.definitions.queries import Query
from dryv.engine.contracts.semantic.definitions.schemas import SchemaOwner
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.modules.semantic.operations import operation_input_field
from dryv.engine.modules.semantic.query_paths import query_relations
from dryv.engine.modules.semantic.schemas import (
    OwnerPath,
    effective_field,
    effective_owners,
    owner_path,
)
from dryv.engine.modules.semantic.validation.common import (
    _child,
    _error,
    _field_type,
    _type_equal,
)
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def _entered_owned(ir: DryvIR, query: Query) -> Iterator[str]:
    """Owned schemas a query reaches by a relation that does not stay with the same owner.

    Following the relation a record is owned through, in either direction, keeps the owner.
    """

    for relation in query_relations(query):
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

    owns_value = operation.owns or operation.owns_output
    if operation.owns is not None and operation.owns_output is not None:
        report("ir.operation.owns_invalid", "owns names an input field or an output field", "owns")
    if operation.owns_output is not None:
        schema = (
            None
            if operation.output is None or not operation.output.value.ref.startswith("#/schemas/")
            else operation.output.value.ref.removeprefix("#/schemas/")
        )
        found = None if schema is None else effective_field(ir, schema, operation.owns_output)
        if (
            found is None
            or found.optional
            or found.nullable
            or found.array is not None
            or operation.query is not None
            or operation.mutation is not None
        ):
            report(
                "ir.operation.owns_invalid",
                "an output owner is a required, single-valued field of the output, filled by "
                "a handwritten body",
                "owns_output",
            )
    owns = operation.owns
    if owns is not None:
        given = operation_input_field(ir, operation, owns)
        if given is None or given.optional or given.array is not None:
            report(
                "ir.operation.owns_invalid",
                "owns names a required, single-valued input field of this operation",
                "owns",
            )
    if owns_value is not None:
        if across or (operation.scope is not None and operation.scope.bindings):
            report(
                "ir.operation.owns_exclusive",
                "owns replaces scope and across; write one of them",
                "owns",
            )

    root: str | None = None
    entered: set[str] = set()
    if operation.query is not None:
        query = ir.queries.get(operation.query.query.ref.removeprefix("#/queries/"))
        if query is not None and not isinstance(query, TransactionQuery):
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
            if declared is not None and owns_value is None and not _scoped_by(operation, declared):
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
            and (
                (
                    isinstance(assigned[0].value, PolicyAssignment)
                    and assigned[0].value.policy == owner.policy
                    and assigned[0].value.name == owner.name
                )
                or (
                    owns is not None
                    and isinstance(assigned[0].value, InputAssignment)
                    and assigned[0].value.port.field == owns
                    and not assigned[0].value.port.path
                )
            )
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
    if owns_value is None and not _scoped_by(operation, path_to_owner):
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
        if operation.facets.schedule is not None:
            values.extend(item.value for item in operation.input.fields or ())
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
