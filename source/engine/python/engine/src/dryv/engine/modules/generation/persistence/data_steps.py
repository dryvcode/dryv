"""A data step lowered to the read or write an ordinary operation would run."""

from __future__ import annotations

from dryv.engine.contracts.generation.context.persistence import (
    AssignmentPlan,
    ColumnPlan,
    DatabaseFailurePlan,
    ParameterPlan,
    PersistencePlan,
    PredicatePlan,
    ReadPlan,
    SelectionPlan,
    SourcePlan,
    TransactionStepPlan,
    WritePlan,
)
from dryv.engine.contracts.generation.packs.document import PackCapabilities
from dryv.engine.contracts.semantic import DryvIR, Operation
from dryv.engine.contracts.semantic.behavior.persistence import Assignment, InputAssignment
from dryv.engine.contracts.semantic.definitions.transactions import (
    DATA_STEPS,
    TransactionStep,
    TransactionValue,
)
from dryv.engine.modules.semantic.data_steps import step_mutation
from dryv.engine.modules.semantic.schemas import soft_delete_marker

from .assignments import source_plan, system_fills
from .guarantees import unique_failures
from .schemas import schema_plan


def uses_data_steps(plan: PersistencePlan) -> bool:
    def walk(steps: list[TransactionStepPlan]) -> bool:
        return any(
            item.definition.kind in DATA_STEPS
            or item.definition.kind == "emit"
            or (item.operation is not None and uses_data_steps(item.operation))
            or walk(item.steps)
            or walk(item.otherwise)
            for item in steps
        )

    return plan.atomic is not None and walk(plan.atomic.steps)


def require_transaction_support(
    plans: list[PersistencePlan], capabilities: PackCapabilities, subject: str
) -> None:
    """A pack must say it runs transactions, and separately that it runs their data steps."""

    if not capabilities.transaction_queries and any(plan.atomic is not None for plan in plans):
        raise ValueError(f"{subject} must declare transaction_queries support")
    if not capabilities.transaction_data_steps and any(uses_data_steps(plan) for plan in plans):
        raise ValueError(f"{subject} must declare transaction_data_steps support")


def data_step_plan(ir: DryvIR, name: str, op: Operation, step: TransactionStep) -> PersistencePlan:
    """The step's values arrive as one row keyed `select.<field>` and `set.<field>`."""

    from .planning import failure_plan, schema_closure, scope_plans

    assert step.target is not None
    root = step.target.ref
    schema_name = root.removeprefix("#/schemas/")
    mutation = step_mutation(ir, step)
    runtime: dict[str, set[str]] = {
        side: {
            item.field
            for item in items
            if isinstance(item.value, TransactionValue) and item.value.kind in {"input", "step"}
        }
        for side, items in (("select", step.select), ("set", step.set))
    }

    def source(side: str, field: str, value: Assignment) -> SourcePlan:
        if field in runtime[side] and not isinstance(value, InputAssignment):
            return SourcePlan(kind="input", name=f"{side}.{field}")
        return source_plan(value)

    selectors = [
        AssignmentPlan(
            field=item.field.field, source=source("select", item.field.field, item.value)
        )
        for item in mutation.select
    ]
    missing = None if step.failure is None else failure_plan(ir, op, step.failure.ref)
    every = [
        SelectionPlan(name=field.name, kind="field", column=ColumnPlan(path=[], field=field.name))
        for field in schema_plan(ir, schema_name).fields
    ]
    read: ReadPlan | None = None
    write: WritePlan | None = None
    if step.kind == "get":
        marker = soft_delete_marker(ir, schema_name)
        read = ReadPlan(
            root=root,
            parameters=[
                ParameterPlan(name=item.field, source=item.source, optional=False)
                for item in selectors
            ],
            where=[
                PredicatePlan(
                    column=ColumnPlan(path=[], field=item.field),
                    operator="equal",
                    parameter=item.field,
                )
                for item in selectors
            ]
            + (
                []
                if marker is None
                else [
                    PredicatePlan(
                        column=ColumnPlan(path=[], field=marker), operator="null", is_null=True
                    )
                ]
            ),
            select=every,
            order=[],
            many=False,
            missing=missing,
        )
    else:
        write = WritePlan(
            root=root,
            kind=mutation.kind,
            select=selectors,
            set=[
                AssignmentPlan(
                    field=item.field.field, source=source("set", item.field.field, item.value)
                )
                for item in mutation.set
            ]
            + system_fills(ir, mutation),
            returning=None if step.kind == "delete" else every,
            missing=missing,
            live_marker=None if mutation.kind == "create" else soft_delete_marker(ir, schema_name),
        )
    scope = scope_plans(ir, root, step.scope)
    required = {root}
    for item in scope:
        for path in item.through:
            required.update((path.source, path.target))
    return PersistencePlan(
        operation=f"#/operations/{name}",
        schemas=[
            schema_plan(ir, ref.removeprefix("#/schemas/"))
            for ref in sorted(schema_closure(ir, required))
        ],
        input=None,
        input_fields=[],
        read=read,
        write=write,
        # The transaction has authorized its caller; the step limits which records.
        authenticated=False,
        policies=[],
        scope=scope,
        checks=[],
        failures=[
            DatabaseFailurePlan(
                kind=item.kind,
                failure=failure_plan(ir, op, item.failure.ref),
                field=None if item.field is None else item.field.field,
                constraint=item.constraint,
            )
            for item in op.database_failures
            if item.field is None or item.field.ref == root
        ]
        + unique_failures(
            ir,
            op.model_copy(update={"mutation": mutation}),
            lambda ref: failure_plan(ir, op, ref),
        ),
        transaction=True,
    )
