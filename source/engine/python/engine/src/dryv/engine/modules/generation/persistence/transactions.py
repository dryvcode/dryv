from __future__ import annotations

from dryv.engine.contracts.generation.context.persistence import (
    CheckPlan,
    FailurePlan,
    PersistencePlan,
    RuntimeFeature,
    TransactionPlan,
    TransactionStepPlan,
)
from dryv.engine.contracts.generation.value_schema import ValueSchema
from dryv.engine.contracts.semantic import DryvIR, Operation
from dryv.engine.contracts.semantic.definitions.transactions import (
    DATA_STEPS,
    TransactionQuery,
    TransactionStep,
)
from dryv.engine.modules.generation.execution.values import ValueSchemas
from dryv.engine.modules.generation.persistence.data_steps import data_step_plan
from dryv.engine.modules.generation.persistence.rules import rule_plan
from dryv.engine.modules.generation.persistence.schemas import field_plan, schema_plan
from dryv.engine.modules.semantic.cache import invalidated_reads
from dryv.engine.modules.semantic.operations import operation_input_fields
from dryv.engine.modules.semantic.schemas import effective_fields
from dryv.engine.modules.semantic.transactions import (
    transaction_isolation,
    validate_transaction_operation,
)


def _raised(steps: list[TransactionStepPlan]) -> set[str]:
    """The events the steps raise themselves, which the operation must not raise again."""

    found: set[str] = set()
    for step in steps:
        if step.definition.kind == "emit" and step.definition.event is not None:
            found.add(step.definition.event.ref)
        if step.operation is not None:
            found.update(item.event for item in step.operation.emissions)
            if step.operation.atomic is not None:
                found |= _raised(step.operation.atomic.steps)
        found |= _raised(step.steps) | _raised(step.otherwise)
    return found


def transaction_plan(
    ir: DryvIR, name: str, op: Operation, query: TransactionQuery, active: frozenset[str]
) -> PersistencePlan:
    from .planning import emission_plans, failure_plan, persistence_plan, schema_closure

    validate_transaction_operation(ir, name, op, query)

    def failure(ref: str) -> FailurePlan:
        return failure_plan(ir, op, ref)

    schemas = ValueSchemas(ir)

    def lower(steps: list[TransactionStep]) -> list[TransactionStepPlan]:
        result: list[TransactionStepPlan] = []
        for step in steps:
            child = None
            input_schema = ValueSchema(type="object")
            output_schema = ValueSchema(type="null")
            if step.operation:
                operation = ir.operations[step.operation.ref.removeprefix("#/operations/")]
                child = persistence_plan(
                    ir, step.operation.ref.removeprefix("#/operations/"), operation, active
                )
                if operation.input and operation.input.schema_:
                    input_schema = schemas.reference(operation.input.schema_.ref)
                else:
                    input_schema = ValueSchema(
                        type="object",
                        properties={
                            field.name: schemas.field(field.field)
                            if field.field
                            else schemas.reference(field.value.ref)
                            for field in operation_input_fields(ir, operation)
                            if field.value is not None
                        },
                        required=[field.name for field in operation_input_fields(ir, operation)],
                        additional_properties=False,
                    )
                if operation.output:
                    output_schema = schemas.reference(operation.output.value.ref)
                    if operation.output.array:
                        output_schema = ValueSchema(
                            type="array",
                            items=output_schema,
                            min_items=operation.output.array.min,
                            max_items=operation.output.array.max,
                        )
            elif step.kind in DATA_STEPS:
                assert step.target is not None
                child = data_step_plan(ir, name, op, step)
                if step.kind != "delete":
                    output_schema = schemas.reference(step.target.ref)
            elif step.event is not None:
                event = ir.events[step.event.ref.removeprefix("#/events/")]
                if event.payload is not None:
                    input_schema = schemas.reference(event.payload.ref)
            elif step.output:
                output_schema = schemas.reference(step.output.ref)
            result.append(
                TransactionStepPlan(
                    definition=step,
                    operation=child,
                    input_schema=schemas.close(input_schema),
                    output_schema=schemas.close(output_schema),
                    delivery=None
                    if step.event is None
                    else ir.events[step.event.ref.removeprefix("#/events/")].delivery,
                    rule=None if step.rule is None else rule_plan(ir, step.rule),
                    failure=None
                    if step.kind != "require" or step.failure is None
                    else failure(step.failure.ref),
                    steps=lower(step.steps),
                    otherwise=lower(step.otherwise),
                )
            )
        return result

    lowered = lower(query.steps)
    atomic = TransactionPlan(
        store=query.store.ref.removeprefix("#/stores/"),
        isolation=transaction_isolation(ir, query),
        read_only=query.read_only,
        steps=lowered,
        result=query.result,
        input_schema=schemas.close(schemas.reference(query.input.ref)),
        output_schema=schemas.close(schemas.reference(query.output.ref)),
    )
    invalidates: set[str] = set(invalidated_reads(ir, op))

    def effects(steps: list[TransactionStepPlan]) -> bool:
        emitted = False
        for step in steps:
            if step.definition.kind == "emit":
                emitted = True
            if step.operation:
                invalidates.update(step.operation.invalidates)
                emitted = emitted or "events" in step.operation.required_runtime_features
            nested = effects(step.steps)
            alternate = effects(step.otherwise)
            emitted = nested or alternate or emitted
        return emitted

    has_events = effects(lowered) or bool(op.emits)
    features: list[RuntimeFeature] = []
    if has_events:
        features.append("events")
    if op.execution.idempotency:
        features.append("idempotency")
    if op.execution.mode == "async":
        features.append("async")
    if op.execution.audit and op.execution.audit.required:
        features.append("audit")
    input_name = query.input.ref.removeprefix("#/schemas/")
    return PersistencePlan(
        emissions=[item for item in emission_plans(ir, op) if item.event not in _raised(lowered)],
        idempotency=op.execution.idempotency,
        retry_attempts=1 if op.execution.retry is None else op.execution.retry.max_attempts,
        retry_backoff=0
        if op.execution.retry is None or op.execution.retry.backoff is None
        else op.execution.retry.backoff.seconds,
        timeout_seconds=None if op.execution.timeout is None else op.execution.timeout.seconds,
        operation=f"#/operations/{name}",
        store=atomic.store,
        atomic=atomic,
        schemas=[
            schema_plan(ir, ref.removeprefix("#/schemas/"))
            for ref in sorted(schema_closure(ir, {query.input.ref}))
        ],
        input=query.input.ref,
        input_fields=[
            field_plan(ir, key, value) for key, value in effective_fields(ir, input_name)
        ],
        authenticated=bool(op.access.authenticated),
        policies=[[item.ref for item in group] for group in op.access.requirements()],
        scope=[],
        checks=[
            CheckPlan(rule=rule_plan(ir, item.rule), failure=failure(item.failure.ref))
            for item in op.checks
        ],
        failures=[],
        transaction=True,
        invalidates=sorted(invalidates),
        required_runtime_features=features,
        cache_seconds=None if op.execution.cache is None else op.execution.cache.ttl.seconds,
        cache_shared=bool(op.execution.cache and op.execution.cache.shared),
    )
