from __future__ import annotations

from dryv.engine.contracts.semantic import (
    DryvIR,
    Operation,
    ReferenceTypeExpression,
    SchemaField,
    TypeExpression,
)
from dryv.engine.contracts.semantic.behavior.persistence import (
    Assignment,
    GeneratedAssignment,
    IncrementAssignment,
    InputAssignment,
    LiteralAssignment,
    PolicyAssignment,
)
from dryv.engine.contracts.semantic.foundation.common import CanonicalValue
from dryv.engine.modules.semantic.operations import (
    batch_selector,
    guaranteed_policies,
    operation_input_field,
    operation_input_fields,
)
from dryv.engine.modules.semantic.query_paths import is_query_entity
from dryv.engine.modules.semantic.schemas import (
    effective_field,
    effective_fields,
    effective_storage_store,
    soft_delete_marker,
)
from dryv.engine.modules.semantic.system_columns import system_fill
from dryv.engine.modules.semantic.validation.common import _child, _error
from dryv.engine.modules.semantic.validation.common.expressions import infer_expression
from dryv.engine.modules.semantic.validation.common.values import _matches
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .schema_storage import (
    effective_primary_key,
    effective_storage_indexes,
    reachable_uniques,
)


def _literal_fits(ir: DryvIR, target: SchemaField, value: CanonicalValue) -> bool:
    """A literal fits its field; for an array field every element must fit the element type."""
    assert target.ref is not None
    element = TypeExpression(root=ReferenceTypeExpression(ref=target.ref))
    if target.array is not None:
        items = value.root
        return isinstance(items, list) and all(
            _matches(ir, element, CanonicalValue.model_validate(item)) for item in items
        )
    return _matches(ir, element, value)


def validate_assignment(
    ir: DryvIR,
    name: str,
    operation: Operation,
    target: SchemaField,
    value: Assignment,
    *,
    selector: bool = False,
) -> None:
    if isinstance(value, InputAssignment):
        port = value.port
        if port.ref != f"#/operations/{name}" or port.direction != "input" or port.field is None:
            raise ValueError("assignment input must reference a field of this operation")
        source = operation_input_field(ir, operation, port.field)
        if source is None or source.value is None or source.value.ref != target.ref:
            raise ValueError("assignment input and target must reference the same property")
        if selector and source.array is not None and source == batch_selector(ir, operation):
            return
        if source.field is not None:
            if bool(source.field.array) != bool(target.array):
                raise ValueError("assignment array usage does not match target")
            if source.field.nullable and not target.nullable:
                raise ValueError("nullable input cannot be assigned to a non-null field")
            if selector and (source.field.optional or source.field.nullable):
                raise ValueError("selector inputs must be required and non-null")
    elif isinstance(value, PolicyAssignment):
        if value.policy.ref not in guaranteed_policies(ir, operation):
            raise ValueError("assignment policy must be certainly passed by the operation's caller")
        policy = ir.policies.get(value.policy.ref.removeprefix("#/policies/"))
        supplied = (
            None
            if policy is None or policy.context is None
            else (policy.context.provides or {}).get(value.name)
        )
        if supplied is None or supplied.ref != target.ref:
            raise ValueError("policy-provided assignment has an incompatible type")
    elif isinstance(value, IncrementAssignment):
        number = ir.properties.primitives.get(
            (target.ref or "").removeprefix("#/properties/primitives/")
        )
        if selector or operation.mutation is None or operation.mutation.kind != "update":
            raise ValueError("an increment can only be assigned in an update")
        if (
            getattr(number, "kind", None) != "integer"
            or target.nullable
            or target.array
            or target.generated is not None
        ):
            raise ValueError("an increment requires a required integer field")
    elif isinstance(value, LiteralAssignment):
        if value.value.root is None:
            if not target.nullable:
                raise ValueError("null literal cannot be assigned to a non-null field")
        elif target.ref is None or not _literal_fits(ir, target, value.value):
            raise ValueError("literal does not satisfy the target field type")
    elif isinstance(value, GeneratedAssignment):
        if selector:
            raise ValueError("selectors require input, policy or literal values")
        if value.kind == "uuid":
            prop = ir.properties.primitives.get(
                (target.ref or "").removeprefix("#/properties/primitives/")
            )
            if getattr(prop, "format", None) != "uuid":
                raise ValueError("generated uuid requires a UUID property")
        elif value.kind == "now":
            prop_time = ir.properties.temporal.get(
                (target.ref or "").removeprefix("#/properties/temporal/")
            )
            if prop_time is None or prop_time.kind != "instant":
                raise ValueError("generated now requires an instant property")
        elif target.default is None:
            raise ValueError("default assignment requires an authored field default")


def _validate_mutation(ir: DryvIR, name: str, op: Operation) -> None:
    mutation = op.mutation
    assert mutation is not None
    if op.query is not None:
        raise ValueError("an operation cannot execute both a read query and a mutation")
    root = mutation.target.ref.removeprefix("#/schemas/")
    if not is_query_entity(ir, root):
        raise ValueError("mutation target must be a stored entity")
    expected = {
        "create": "create",
        "update": "update",
        "delete": "delete",
        "soft-delete": "delete",
    }[mutation.kind]
    if op.role != expected:
        raise ValueError(f"mutation requires operation role {expected!r}")
    declared = {failure.ref for failure in op.failures}
    if (
        mutation.kind != "create"
        and not mutation.on_missing
        and (mutation.missing is None or mutation.missing.ref not in declared)
    ):
        raise ValueError("update and delete require a declared missing-result failure")
    fields = dict(effective_fields(ir, root))
    batch = batch_selector(ir, op)
    if batch is not None and (
        len(mutation.select) != 1
        or list(effective_primary_key(ir, root) or ()) != [mutation.select[0].field.field]
        or batch.optional
        or (batch.field and batch.field.nullable)
        or not batch.array
        or not batch.array.min
        or not batch.array.max
        or mutation.kind not in {"update", "delete"}
        or mutation.missing is None
        or mutation.returning
        or any(
            isinstance(item.value, InputAssignment) and item.value.port.field == batch.name
            for item in mutation.set
        )
        or any(item.field.field == mutation.select[0].field.field for item in mutation.set)
    ):
        raise ValueError(
            "batch selection requires a nonempty bounded list of primary keys, a missing failure, no key change or return"
        )
    for bindings, selector in ((mutation.select, True), (mutation.set, False)):
        seen: set[str] = set()
        for item in bindings:
            if (
                item.field.ref != mutation.target.ref
                or item.field.field not in fields
                or item.field.field in seen
            ):
                raise ValueError("mutation fields must be unique fields of the target")
            seen.add(item.field.field)
            target = fields[item.field.field]
            if not selector and target.generated is not None:
                raise ValueError("generated columns cannot be assigned")
            if target.kind != "property" or target.related or (target.array and selector):
                raise ValueError(
                    "mutations require persisted property fields (arrays only as values)"
                )
            if target.policy is not None:
                required_policy = target.policy.read if selector else target.policy.write
                if required_policy is not None and required_policy.ref not in op.access.required():
                    raise ValueError("operation must require the mutation field's policy")
            validate_assignment(ir, name, op, target, item.value, selector=selector)
            if (
                not selector
                and isinstance(item.value, InputAssignment)
                and target.mutation in {"system", "context", "transition"}
            ):
                raise ValueError("caller input cannot assign a managed field")
            if not selector and mutation.kind != "create" and target.mutation == "fixed":
                raise ValueError("updates cannot change fixed fields")
    if mutation.kind != "create":
        selected = {item.field.field for item in mutation.select}
        keys = [set(effective_primary_key(ir, root) or ())]
        keys += [
            set(index.fields)
            for index in effective_storage_indexes(ir, root)
            if index.unique and index.where is None
        ]
        if not any(key and key <= selected for key in keys):
            raise ValueError("mutation selector must constrain a unique key")
    else:
        assigned = {item.field.field for item in mutation.set}
        if mutation.on_conflict:
            key = set(effective_primary_key(ir, root) or ())
            if not key or not key <= assigned:
                raise ValueError("on_conflict requires assignments for the whole primary key")
            if op.scope or soft_delete_marker(ir, root):
                raise ValueError("on_conflict cannot bypass record scope or restore a deleted row")
            updated = assigned - key
            if mutation.on_conflict == "update" and (
                not updated
                or any(fields[k].mutation in {"fixed", "system", "transition"} for k in updated)
            ):
                raise ValueError("conflict update requires writable non-key assignments")
        if any(
            name not in assigned
            and field.generated is None
            and not field.optional
            and not field.nullable
            and field.default is None
            and system_fill(ir, field) is None
            for name, field in fields.items()
        ):
            raise ValueError("create must assign every required field without an authored default")
    marker_name = soft_delete_marker(ir, mutation.target.ref.removeprefix("#/schemas/"))
    if marker_name is not None:
        if mutation.kind == "delete":
            raise ValueError("this schema marks records deleted; use a soft delete")
        if mutation.kind == "soft-delete" and [item.field.field for item in mutation.set] != [
            marker_name
        ]:
            raise ValueError(f"soft delete assigns the declared marker {marker_name!r}")
        if mutation.kind == "update" and any(
            item.field.field == marker_name for item in mutation.set
        ):
            raise ValueError("only a soft delete writes the deletion marker")
    if mutation.kind == "soft-delete":
        if len(mutation.set) != 1:
            raise ValueError("soft delete must assign one nullable instant marker")
        marker = fields[mutation.set[0].field.field]
        temporal = ir.properties.temporal.get(
            (marker.ref or "").removeprefix("#/properties/temporal/")
        )
        if (
            not marker.nullable
            or temporal is None
            or temporal.kind != "instant"
            or not isinstance(mutation.set[0].value, GeneratedAssignment)
            or mutation.set[0].value.kind != "now"
        ):
            raise ValueError("soft delete marker must be nullable instant assigned now")
    if op.scope is not None and any(
        binding.root_ref() != mutation.target.ref for binding in op.scope.bindings
    ):
        raise ValueError("mutation scope must constrain the mutation target")
    if mutation.returning is None:
        if op.output is not None:
            raise ValueError("mutation output requires a returning schema")
    else:
        shape = ir.schemas.get(mutation.returning.ref.removeprefix("#/schemas/"))
        if (
            shape is None
            or shape.projection is None
            or shape.projection.source != mutation.target
            or shape.projection.purpose != "read"
        ):
            raise ValueError("mutation returning must be a read projection of the target")
        if op.output is None or op.output.array is not None:
            raise ValueError("mutation returning requires a scalar output")
        if mutation.envelope is None:
            if op.output.value.ref != mutation.returning.ref:
                raise ValueError("mutation output must match the returning schema")
        else:
            envelope = dict(effective_fields(ir, op.output.value.ref.removeprefix("#/schemas/")))
            if (
                set(envelope) != {mutation.envelope}
                or envelope[mutation.envelope].ref != mutation.returning.ref
            ):
                raise ValueError("mutation envelope must contain exactly the returning field")
    store = effective_storage_store(ir, root)
    for app in ir.applications.values():
        if (
            store is not None
            and any(port.ref == f"#/operations/{name}" for port in app.provides)
            and not any(
                access.write and access.store.ref == f"#/stores/{store}" for access in app.stores
            )
        ):
            raise ValueError("provider application requires write access to the mutation store")


def validate_persistence(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for name, op in ir.operations.items():
        path = _child("#/operations", name)
        try:
            if op.mutation is not None:
                _validate_mutation(ir, name, op)
            for binding in [] if op.scope is None else op.scope.bindings:
                # The target of a relation path is another record; a deleted one must not grant access.
                if binding.through and soft_delete_marker(
                    ir, binding.target.ref.removeprefix("#/schemas/")
                ):
                    raise ValueError(
                        "ownership through a record that can be deleted is not yet supported"
                    )
            declared = {failure.ref for failure in op.failures}
            if (op.mutation is not None or op.query is not None) and op.facets.http is not None:
                mapped = {item.failure.ref for item in op.facets.http.failures}
                if not declared <= mapped:
                    raise ValueError(
                        "all declared persistence failures require explicit HTTP mappings"
                    )
            for item in op.database_failures:
                if item.failure.ref not in declared:
                    raise ValueError("database failure mappings must reference declared failures")
                if (
                    item.field is not None
                    and effective_field(
                        ir, item.field.ref.removeprefix("#/schemas/"), item.field.field
                    )
                    is None
                ):
                    raise ValueError("database failure mapping field does not resolve")
            if op.mutation is not None and op.mutation.kind in {"create", "update"}:
                target = op.mutation.target.ref.removeprefix("#/schemas/")
                for _, rule in reachable_uniques(ir, op.mutation):
                    if rule.failure.ref not in declared:
                        raise ValueError(
                            f"writing {target!r} can break a unique rule, so the operation "
                            f"must declare {rule.failure.ref!r}"
                        )
            contexts: dict[str, TypeExpression] = {}
            if op.input is not None and op.input.schema_ is not None:
                contexts["input"] = TypeExpression(
                    root=ReferenceTypeExpression(ref=op.input.schema_.ref)
                )
            else:
                # Named input fields use the same field names as expression contexts.
                for field in operation_input_fields(ir, op):
                    if field.value is not None:
                        contexts[field.name] = TypeExpression(
                            root=ReferenceTypeExpression(ref=field.value.ref)
                        )
            for check in op.checks:
                if (
                    check.failure.ref not in declared
                    or infer_expression(ir, check.rule, contexts).kind != "boolean"
                ):
                    raise ValueError(
                        "operation checks require a typed boolean expression and a declared failure"
                    )
        except ValueError as error:
            diagnostics.append(_error("ir.persistence.invalid", str(error), path))
    return diagnostics
