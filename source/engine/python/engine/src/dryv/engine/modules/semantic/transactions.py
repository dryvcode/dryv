"""Static data flow and effect boundaries for transactional queries."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR, Operation
from dryv.engine.contracts.semantic.definitions.schemas import FieldShape, SchemaField
from dryv.engine.contracts.semantic.definitions.transactions import (
    TransactionIsolation,
    TransactionQuery,
    TransactionStep,
    TransactionValue,
)
from dryv.engine.modules.semantic.execution import children, resolve_path, shape
from dryv.engine.modules.semantic.operations import operation_input_fields
from dryv.engine.modules.semantic.schemas import effective_storage_store


def value_shape(
    ir: DryvIR, query: TransactionQuery, value: TransactionValue, available: dict[str, FieldShape]
) -> FieldShape:
    if value.kind == "input":
        return resolve_path(ir, query.input.ref, value.path)
    if value.kind == "step":
        if value.step not in available:
            raise ValueError("transaction source must reference an earlier available step")
        field = available[value.step]
        if not value.path:
            return field
        if field.ref is None or field.array or field.optional or field.nullable:
            raise ValueError("transaction path requires a present named object")
        return resolve_path(ir, field.ref, value.path)
    if value.kind == "policy":
        assert value.policy is not None and value.name is not None
        policy = ir.policies[value.policy.ref.removeprefix("#/policies/")]
        target = None if policy.context is None else (policy.context.provides or {}).get(value.name)
        if target is None:
            raise ValueError("transaction policy value does not resolve")
        return resolve_path(ir, target.ref, value.path)
    raise ValueError("literal/object bindings require a target type")


def validate_value(
    ir: DryvIR,
    query: TransactionQuery,
    value: TransactionValue,
    target: FieldShape,
    available: dict[str, FieldShape],
) -> None:
    if value.kind == "object":
        fields = children(ir, target)
        if not value.fields.keys() <= fields.keys() or any(
            not item.optional and name not in value.fields for name, item in fields.items()
        ):
            raise ValueError(
                "transaction object must provide required fields without unknown fields"
            )
        for name, child in value.fields.items():
            validate_value(ir, query, child, fields[name], available)
    elif value.kind == "literal":
        from dryv.engine.modules.semantic.validation.common.values import _matches_field_target

        if value.value is None or not _matches_field_target(
            ir, SchemaField.model_validate(target.model_dump(by_alias=True)), value.value
        ):
            raise ValueError("transaction literal does not match target")
    else:
        source = value_shape(ir, query, value, available)
        if (
            source.ref != target.ref
            or source.kind != target.kind
            or source.array != target.array
            or (source.optional and not target.optional)
            or (source.nullable and not target.nullable)
        ):
            raise ValueError("transaction binding types or usage differ")


def transaction_operations(query: TransactionQuery) -> list[str]:
    result: list[str] = []

    def walk(steps: list[TransactionStep]) -> None:
        for step in steps:
            if step.operation:
                result.append(step.operation.ref)
            walk(step.steps)
            walk(step.otherwise)

    walk(query.steps)
    return result


def validate_transaction(
    ir: DryvIR, query: TransactionQuery, active: frozenset[str] = frozenset()
) -> None:
    if query.store.ref.removeprefix("#/stores/") not in ir.stores:
        raise ValueError("transaction store does not resolve")
    if (
        query.input.ref.removeprefix("#/schemas/") not in ir.schemas
        or query.output.ref.removeprefix("#/schemas/") not in ir.schemas
    ):
        raise ValueError("transaction input/output schema does not resolve")
    names: set[str] = set()

    def validate_context(source: TransactionValue, available: dict[str, FieldShape]) -> None:
        if source.kind == "object":
            for child in source.fields.values():
                validate_context(child, available)
        elif source.kind != "literal":
            value_shape(ir, query, source, available)

    def walk(steps: list[TransactionStep], available: dict[str, FieldShape]) -> None:
        for step in steps:
            if step.name in names:
                raise ValueError("transaction step names must be unique across scopes")
            names.add(step.name)
            if step.kind == "call":
                assert step.operation is not None
                ref = step.operation.ref
                if ref in active:
                    raise ValueError("transaction operation calls cannot recurse")
                op = ir.operations.get(ref.removeprefix("#/operations/"))
                if (
                    op is None
                    or op.execution.mode == "async"
                    or (
                        op.query is None
                        and op.mutation is None
                        and (
                            op.effects is None
                            or op.effects.transaction != "participant"
                            or op.effects.external
                        )
                    )
                ):
                    raise ValueError(
                        "transaction calls require synchronous database-backed operations"
                    )
                if op.execution.audit is not None and op.execution.audit.required:
                    raise ValueError("transaction audit requires an explicit adapter")
                if query.read_only and (op.emits or op.execution.invalidates):
                    raise ValueError(
                        "read-only transactions cannot emit events or invalidate caches"
                    )
                if op.input is not None and op.input.schema_ is not None:
                    validate_value(
                        ir, query, step.input, shape(ir, op.input.schema_.ref), available
                    )
                else:
                    if step.input.kind != "object":
                        raise ValueError("named operation inputs require an object binding")
                    fields = {item.name: item for item in operation_input_fields(ir, op)}
                    if step.input.fields.keys() != fields.keys():
                        raise ValueError("transaction call must bind every named operation input")
                    for name, item in fields.items():
                        if item.value is None:
                            raise ValueError("operation input type unavailable")
                        validate_value(
                            ir, query, step.input.fields[name], shape(ir, item.value.ref), available
                        )
                store: str | None
                if op.query is None and op.mutation is None:
                    assert op.effects is not None
                    stores = {
                        item.ref.removeprefix("#/stores/")
                        for item in [*op.effects.reads, *op.effects.writes]
                    }
                    if stores != {query.store.ref.removeprefix("#/stores/")}:
                        raise ValueError("custom transaction calls cannot cross stores")
                    if query.read_only and op.effects.writes:
                        raise ValueError(
                            "read-only transaction cannot call a writing custom participant"
                        )
                    store = query.store.ref.removeprefix("#/stores/")
                elif op.mutation is not None:
                    store = effective_storage_store(
                        ir, op.mutation.target.ref.removeprefix("#/schemas/")
                    )
                    if query.read_only:
                        raise ValueError("read-only transaction cannot write")
                else:
                    assert op.query is not None
                    child = ir.queries[op.query.query.ref.removeprefix("#/queries/")]
                    if isinstance(child, TransactionQuery):
                        store = child.store.ref.removeprefix("#/stores/")
                        if (
                            child.isolation is not None
                            and query.isolation is not None
                            and child.isolation != query.isolation
                        ):
                            raise ValueError("nested transaction isolation conflicts with parent")
                        if query.read_only and not child.read_only:
                            raise ValueError(
                                "read-only transaction cannot call a read-write transaction"
                            )
                        validate_transaction(ir, child, active | {ref})
                    else:
                        store = effective_storage_store(
                            ir, child.root.ref.removeprefix("#/schemas/")
                        )
                if store != query.store.ref.removeprefix("#/stores/"):
                    raise ValueError("transaction calls cannot cross stores")
                if op.output:
                    field = shape(ir, op.output.value.ref)
                    if op.output.array:
                        field = field.model_copy(update={"array": op.output.array})
                    available[step.name] = field
            elif step.kind in {"evaluate", "require", "branch"}:
                assert step.rule is not None
                if step.rule.ref.removeprefix("#/expressions/") not in ir.expressions:
                    raise ValueError("transaction expression does not resolve")
                if step.input.kind != "object":
                    raise ValueError("expression contexts require named bindings")
                validate_context(step.input, available)
                if step.failure and step.failure.ref.removeprefix("#/failures/") not in ir.failures:
                    raise ValueError("transaction failure does not resolve")
                if step.output:
                    available[step.name] = shape(ir, step.output.ref)
                if step.kind == "branch":
                    walk(step.steps, dict(available))
                    walk(step.otherwise, dict(available))
            else:
                for recovered in step.recover:
                    if recovered.ref.removeprefix("#/failures/") not in ir.failures:
                        raise ValueError("savepoint failure does not resolve")
                walk(step.steps, dict(available))

    available: dict[str, FieldShape] = {}
    walk(query.steps, available)
    validate_value(ir, query, query.result, shape(ir, query.output.ref), available)


def validate_transaction_operation(
    ir: DryvIR, name: str, op: Operation, query: TransactionQuery
) -> None:
    if query.read_only and (op.emits or op.execution.invalidates):
        raise ValueError("read-only transactions cannot emit events or invalidate caches")
    if op.input is None or op.input.schema_ is None or op.input.schema_.ref != query.input.ref:
        raise ValueError("transaction operation must use its declared input schema")
    if op.output is None or op.output.array is not None or op.output.value.ref != query.output.ref:
        raise ValueError("transaction operation must use its declared output schema")
    if op.query is not None and (op.query.parameters or op.query.envelope or op.query.missing):
        raise ValueError(
            "transaction query binds its complete input and result without read-query parameters/envelopes"
        )
    if op.scope is not None:
        raise ValueError("transaction scope belongs to each called operation")
    if op.execution.cache is not None:
        raise ValueError("transaction query results cannot use shared result caching")
    required = {item.ref for item in op.access.policies}
    for called in transaction_operations(query):
        child = ir.operations[called.removeprefix("#/operations/")]
        if not {item.ref for item in child.access.policies} <= required:
            raise ValueError("transaction operation must require policies needed by its calls")
    validate_transaction(ir, query, frozenset({f"#/operations/{name}"}))
    transaction_isolation(ir, query)


def transaction_isolation(ir: DryvIR, query: TransactionQuery) -> TransactionIsolation | None:
    """One outer unit inherits every explicit nested requirement without weakening it."""
    requirements: set[TransactionIsolation] = set()
    visited: set[str] = set()

    def collect(item: TransactionQuery) -> None:
        if item.isolation is not None:
            requirements.add(item.isolation)
        for ref in transaction_operations(item):
            if ref in visited:
                continue
            visited.add(ref)
            operation = ir.operations[ref.removeprefix("#/operations/")]
            if operation.query is not None:
                child = ir.queries[operation.query.query.ref.removeprefix("#/queries/")]
                if isinstance(child, TransactionQuery):
                    collect(child)

    collect(query)
    if len(requirements) > 1:
        raise ValueError("nested transaction isolation conflicts with outer requirements")
    return next(iter(requirements), None)
