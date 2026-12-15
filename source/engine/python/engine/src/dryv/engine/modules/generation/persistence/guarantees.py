"""Plan entries that follow from declarations rather than from what an operation wrote."""

from __future__ import annotations

from collections.abc import Callable

from dryv.engine.contracts.generation.context.persistence import (
    ColumnPlan,
    DatabaseFailurePlan,
    FailurePlan,
    OrderPlan,
)
from dryv.engine.contracts.semantic import DryvIR, Operation
from dryv.engine.contracts.semantic.definitions.queries import Query
from dryv.engine.modules.semantic.validation.definitions.schema_storage import (
    effective_primary_key,
    effective_uniques,
)

from .paths import path_plan


def unique_failures(
    ir: DryvIR, op: Operation, failure: Callable[[str], FailurePlan]
) -> list[DatabaseFailurePlan]:
    """The failure each unique rule of a written schema names."""

    if op.mutation is None or op.mutation.kind not in {"create", "update"}:
        return []
    target = op.mutation.target.ref.removeprefix("#/schemas/")
    return [
        DatabaseFailurePlan(
            kind="unique", failure=failure(rule.failure.ref), field=None, constraint=constraint
        )
        for constraint, rule in effective_uniques(ir, target)
    ]


def order_plans(ir: DryvIR, root: str, query: Query) -> list[OrderPlan]:
    """The declared order; keyset paging completes it with the primary key."""

    order = [
        OrderPlan(
            column=ColumnPlan(
                path=path_plan(ir, root, item.column.path), field=item.column.field.field
            ),
            direction=item.direction,
        )
        for item in query.order
    ]
    if query.keyset is None:
        return order
    declared = {item.column.field.field for item in query.order if not item.column.path}
    return order + [
        OrderPlan(column=ColumnPlan(path=[], field=column), direction="asc")
        for column in effective_primary_key(ir, root) or ()
        if column not in declared
    ]
