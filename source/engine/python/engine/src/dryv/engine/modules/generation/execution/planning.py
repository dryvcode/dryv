from __future__ import annotations

import hashlib

from dryv.engine.contracts.generation.execution import (
    EventExecutionPlan,
    ExecutionPlan,
    ExecutionStorePlan,
    ListenerPlan,
    OperationExecutionPlan,
    ValueSchema,
    WorkflowExecutionPlan,
)
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.behavior.workflows import WaitStep, WorkflowStep
from dryv.engine.modules.generation.persistence.planning import persistence_plan
from dryv.engine.modules.semantic.execution import (
    shape,
    validate_calls,
    validate_payload,
    validate_structure,
)
from dryv.engine.modules.semantic.operations import operation_input_fields

from .values import ValueSchemas


def execution_plan(ir: DryvIR, application: str) -> ExecutionPlan:
    validate_calls(ir)
    app = ir.applications[application]
    if app.execution is None:
        raise ValueError("durable execution requires explicit application.execution")
    coordinator = app.execution.store.ref.removeprefix("#/stores/")
    if coordinator not in ir.stores or ir.stores[coordinator].execution is None:
        raise ValueError("coordinator store must declare execution infrastructure")
    allowed = {item.ref for item in app.provides}
    workflows = {item.ref for item in app.execution.workflows}
    pending = list(workflows)
    while pending:
        ref = pending.pop()
        name = ref.removeprefix("#/workflows/")
        if name not in ir.workflows:
            raise ValueError(f"unknown execution workflow {ref}")
        for step in ir.workflows[name].steps.values():
            compensation = getattr(step, "compensation", None)
            if compensation is not None:
                allowed.add(compensation.operation.ref)
            if step.kind == "operation":
                allowed.add(step.operation.ref)
            if isinstance(step, WorkflowStep) and step.workflow.ref not in workflows:
                workflows.add(step.workflow.ref)
                pending.append(step.workflow.ref)
    from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
    from dryv.engine.modules.semantic.transactions import transaction_operations

    pending_operations = list(allowed)
    while pending_operations:
        current = ir.operations[pending_operations.pop().removeprefix("#/operations/")]
        target = (
            None
            if current.query is None
            else ir.queries.get(current.query.query.ref.removeprefix("#/queries/"))
        )
        if current.mutation is not None:
            from dryv.engine.modules.semantic.storage_hooks import hooks_for

            for hook in hooks_for(ir, current.mutation.target.ref.removeprefix("#/schemas/")):
                if hook.operation.ref not in allowed:
                    allowed.add(hook.operation.ref)
                    pending_operations.append(hook.operation.ref)
        if isinstance(target, TransactionQuery):
            for called in transaction_operations(target):
                if called not in allowed:
                    allowed.add(called)
                    pending_operations.append(called)
    schemas = ValueSchemas(ir)
    operations: dict[str, OperationExecutionPlan] = {}
    stores = {coordinator}
    for ref in sorted(allowed):
        name = ref.removeprefix("#/operations/")
        op = ir.operations[name]
        if op.execution.audit is not None and op.execution.audit.required:
            raise ValueError("generic operation audit requires an explicit audit adapter")
        fields = operation_input_fields(ir, op)
        if op.input is not None and op.input.schema_ is not None:
            input_schema = schemas.reference(op.input.schema_.ref)
        else:
            input_schema = ValueSchema(
                type="object",
                properties={
                    item.name: schemas.reference(item.value.ref)
                    for item in fields
                    if item.value is not None
                },
                required=[
                    item.name for item in fields if item.field is None or not item.field.optional
                ],
                additional_properties=False,
            )
        output_schema = (
            ValueSchema(type="null")
            if op.output is None
            else schemas.reference(op.output.value.ref)
        )
        if op.output is not None and op.output.array is not None:
            output_schema = ValueSchema(type="array", items=output_schema)
        persistence = (
            None
            if op.query is None
            and op.mutation is None
            and (op.effects is None or op.effects.transaction != "participant")
            else persistence_plan(ir, name, op)
        )
        if persistence is not None:
            store = persistence.store
            if store is None or store not in ir.stores or ir.stores[store].execution is None:
                raise ValueError(
                    f"durable operation {ref} requires store-owned execution infrastructure"
                )
            stores.add(store)
        bindings = {item.event.ref: item for item in op.emissions}
        if len(bindings) != len(op.emissions) or not bindings.keys() <= {
            item.ref for item in op.emits
        }:
            raise ValueError(f"{ref}: emission bindings must uniquely name declared emitted events")
        for emitted in op.emits:
            payload_event = ir.events[emitted.ref.removeprefix("#/events/")]
            if payload_event.payload is not None and emitted.ref not in bindings:
                raise ValueError(f"{ref}: payload event {emitted.ref} requires an explicit binding")
            if emitted.ref in bindings and payload_event.payload is not None:
                validate_payload(
                    ir, op, bindings[emitted.ref].payload, shape(ir, payload_event.payload.ref)
                )
        operations[ref] = OperationExecutionPlan(
            id=ref,
            persistence=persistence,
            input_names=[item.name for item in fields],
            schema_input=op.input is not None and op.input.schema_ is not None,
            input_schema=schemas.close(input_schema),
            output_schema=schemas.close(output_schema),
            emissions=op.emissions,
            max_attempts=1 if op.execution.retry is None else op.execution.retry.max_attempts,
            backoff=0
            if op.execution.retry is None or op.execution.retry.backoff is None
            else op.execution.retry.backoff.seconds,
            timeout=None if op.execution.timeout is None else op.execution.timeout.seconds,
            idempotency=op.execution.idempotency,
            authenticated=op.access.authenticated,
            policies=[[item.ref for item in group] for group in op.access.requirements()],
            emitted_events=[item.ref for item in op.emits],
            external=persistence is None,
        )
    wf_plans: dict[str, WorkflowExecutionPlan] = {}
    for ref in sorted(workflows):
        workflow_definition = ir.workflows[ref.removeprefix("#/workflows/")]
        validate_structure(ref, workflow_definition)
        for step in workflow_definition.steps.values():
            if isinstance(step, WaitStep) and not step.correlation:
                raise ValueError(f"{ref}: durable waits require explicit correlation")
        wf_plans[ref] = WorkflowExecutionPlan(
            definition=workflow_definition,
            input_schemas=[
                schemas.close(schemas.reference(port.value.ref))
                for port in workflow_definition.inputs
            ],
            output_schemas=[
                schemas.close(schemas.reference(port.value.ref))
                for port in workflow_definition.outputs
            ],
        )
    events: dict[str, EventExecutionPlan] = {}
    needed = {
        event.ref
        for ref in allowed
        for event in ir.operations[ref.removeprefix("#/operations/")].emits
    }
    needed.update(
        step.event.ref
        for wf in wf_plans.values()
        for step in wf.definition.steps.values()
        if isinstance(step, WaitStep)
    )
    for name, event_definition in sorted(ir.events.items()):
        ref = f"#/events/{name}"
        listeners = [
            ListenerPlan(
                kind=item.kind,
                target=item.operation.ref if item.kind == "operation" else item.workflow.ref,
            )
            for item in event_definition.listeners
        ]
        owned = [item for item in listeners if item.target in allowed or item.target in workflows]
        if ref not in needed and not owned:
            continue
        if any(item not in owned for item in listeners):
            raise ValueError(
                f"{ref}: cross-application listeners require an explicit transport adapter"
            )
        payload = (
            ValueSchema(type="null")
            if event_definition.payload is None
            else schemas.reference(event_definition.payload.ref)
        )
        events[ref] = EventExecutionPlan(
            id=ref,
            payload=schemas.close(payload),
            delivery=event_definition.delivery,
            listeners=owned,
        )
    grants = {item.store.ref.removeprefix("#/stores/") for item in app.stores if item.write}
    if not stores <= grants:
        raise ValueError(
            "execution application requires explicit write access to every execution store"
        )
    return ExecutionPlan(
        application=application,
        coordinator=coordinator,
        stores=[
            ExecutionStorePlan(name=name, namespace=layout.namespace)
            for name in sorted(stores)
            if (layout := ir.stores[name].execution) is not None
        ],
        operations=operations,
        events=events,
        workflows=wf_plans,
    )


def plan_digest(plan: ExecutionPlan) -> str:
    return hashlib.sha256(plan.model_dump_json(by_alias=True).encode()).hexdigest()
