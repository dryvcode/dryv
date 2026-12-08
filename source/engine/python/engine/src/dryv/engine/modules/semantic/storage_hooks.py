"""Typed change contexts and effect-cycle validation for storage-owned operation hooks."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR, Operation
from dryv.engine.contracts.semantic.definitions.hooks import StorageHook
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.modules.semantic.execution import resolve_path, shape
from dryv.engine.modules.semantic.operations import operation_input_fields
from dryv.engine.modules.semantic.schemas import effective_fields, effective_storage_store
from dryv.engine.modules.semantic.transactions import transaction_operations


def hooks_for(
    ir: DryvIR, schema_name: str, seen: frozenset[str] = frozenset()
) -> list[StorageHook]:
    if schema_name in seen:
        raise ValueError("cyclic schema inheritance cannot contribute storage hooks")
    schema = ir.schemas[schema_name]
    inherited = (
        []
        if schema.extends is None
        else hooks_for(ir, schema.extends.ref.removeprefix("#/schemas/"), seen | {schema_name})
    )
    local = (
        []
        if schema.facets is None or schema.facets.storage is None
        else schema.facets.storage.hooks
    )
    values = [*inherited, *local]
    if len({hook.name for hook in values}) != len(values):
        raise ValueError("storage hook names must be unique across inheritance")
    return values


def validate_storage_hooks(ir: DryvIR, schema_name: str) -> None:
    schema_ref = f"#/schemas/{schema_name}"
    for hook in hooks_for(ir, schema_name):
        op = ir.operations.get(hook.operation.ref.removeprefix("#/operations/"))
        if op is None:
            raise ValueError("storage hook operation does not resolve")
        targets = (
            dict(effective_fields(ir, op.input.schema_.ref.removeprefix("#/schemas/")))
            if op.input is not None and op.input.schema_ is not None
            else {
                field.name: shape(ir, field.value.ref)
                for field in operation_input_fields(ir, op)
                if field.value is not None
            }
        )
        if not hook.inputs.keys() <= targets.keys() or any(
            not value.optional and name not in hook.inputs for name, value in targets.items()
        ):
            raise ValueError("hook must bind every required input without unknown fields")
        for name, binding in hook.inputs.items():
            target = targets[name]
            if binding.source == "change-id":
                if (
                    target.ref is None
                    or not target.ref.startswith("#/properties/primitives/")
                    or ir.properties.primitives[
                        target.ref.removeprefix("#/properties/primitives/")
                    ].type
                    != "string"
                ):
                    raise ValueError("change identity requires a string input")
                continue
            source = resolve_path(ir, schema_ref, binding.path)
            if (
                source.kind != target.kind
                or source.ref != target.ref
                or source.array != target.array
                or (source.optional and not target.optional)
                or (source.nullable and not target.nullable)
            ):
                raise ValueError("hook change binding type does not match operation input")
        if hook.timing != "after-commit":
            if op.execution.mode == "async" or (
                op.query is None
                and op.mutation is None
                and (
                    op.effects is None
                    or op.effects.transaction != "participant"
                    or op.effects.external
                )
            ):
                raise ValueError(
                    "synchronous storage hooks require transactional database operations"
                )
            store = effective_storage_store(ir, schema_name)
            for target_schema in operation_writes(ir, op):
                if effective_storage_store(ir, target_schema) != store:
                    raise ValueError("synchronous hooks cannot cross stores")

    def walk(current: str, active: frozenset[str]) -> None:
        if current in active:
            raise ValueError(
                "recursive storage hook effects require an explicitly bounded implementation"
            )
        for hook in hooks_for(ir, current):
            op = ir.operations[hook.operation.ref.removeprefix("#/operations/")]
            for target in operation_writes(ir, op):
                walk(target, active | {current})

    walk(schema_name, frozenset())


def operation_writes(ir: DryvIR, op: Operation, seen: frozenset[str] = frozenset()) -> set[str]:
    if op.mutation is not None:
        return {op.mutation.target.ref.removeprefix("#/schemas/")}
    if op.query is not None:
        query = ir.queries[op.query.query.ref.removeprefix("#/queries/")]
        if isinstance(query, TransactionQuery):
            result: set[str] = set()
            for ref in transaction_operations(query):
                if ref not in seen:
                    result.update(
                        operation_writes(
                            ir, ir.operations[ref.removeprefix("#/operations/")], seen | {ref}
                        )
                    )
            return result
    return set()
