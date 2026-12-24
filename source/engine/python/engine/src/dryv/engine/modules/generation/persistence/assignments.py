from __future__ import annotations

from collections.abc import Callable

from dryv.engine.contracts.generation.context.persistence import (
    AssignmentPlan,
    ColumnPlan,
    FailurePlan,
    SelectionPlan,
    SourcePlan,
    WritePlan,
)
from dryv.engine.contracts.semantic import DryvIR, Operation
from dryv.engine.contracts.semantic.behavior.persistence import (
    Assignment,
    IncrementAssignment,
    InputAssignment,
    LiteralAssignment,
    Mutation,
    PolicyAssignment,
)
from dryv.engine.contracts.semantic.foundation.common import CanonicalValue
from dryv.engine.modules.semantic.operations import batch_selector
from dryv.engine.modules.semantic.schemas import (
    effective_fields,
    soft_delete_marker,
)
from dryv.engine.modules.semantic.system_columns import system_fill
from dryv.engine.modules.semantic.validation.definitions.schema_storage import effective_primary_key


def source_plan(value: Assignment) -> SourcePlan:
    if isinstance(value, InputAssignment):
        return SourcePlan(kind="input", name=value.port.field or "")
    if isinstance(value, PolicyAssignment):
        return SourcePlan(kind="policy", policy=value.policy.ref, name=value.name)
    if isinstance(value, IncrementAssignment):
        return SourcePlan(kind="increment", value=CanonicalValue.model_validate(value.by))
    if isinstance(value, LiteralAssignment):
        return SourcePlan(kind="literal", value=value.value)
    return SourcePlan(kind=value.kind)


def system_fills(ir: DryvIR, mutation: Mutation) -> list[AssignmentPlan]:
    """On create, the system columns the operation does not assign, filled as `system_fill` says."""
    if mutation.kind != "create":
        return []
    root = mutation.target.ref.removeprefix("#/schemas/")
    assigned = {item.field.field for item in mutation.set}
    fills: list[AssignmentPlan] = []
    for field_name, field in effective_fields(ir, root):
        fill = None if field_name in assigned else system_fill(ir, field)
        if fill is not None:
            fills.append(AssignmentPlan(field=field_name, source=SourcePlan(kind=fill)))
    return fills


def write_plan(ir: DryvIR, op: Operation, failure: Callable[[str], FailurePlan]) -> WritePlan:
    """Resolve selectors, generated assignments and the exact affected projection."""
    assert op.mutation is not None
    mutation = op.mutation
    returning: list[SelectionPlan] | None = None
    if mutation.returning:
        schema = ir.schemas[mutation.returning.ref.removeprefix("#/schemas/")]
        assert schema.projection is not None
        returning = [
            SelectionPlan(name=alias, kind="field", column=ColumnPlan(field=mapping.source_field))
            for alias, mapping in schema.projection.fields.items()
        ]
    conflict_key = (
        list(effective_primary_key(ir, mutation.target.ref.removeprefix("#/schemas/")) or ())
        if mutation.on_conflict
        else []
    )
    batch = batch_selector(ir, op)
    return WritePlan(
        batch_input=batch.name if batch else None,
        on_conflict=mutation.on_conflict,
        conflict_key=conflict_key,
        conflict_updates=[
            item.field.field for item in mutation.set if item.field.field not in conflict_key
        ]
        if mutation.on_conflict == "update"
        else [],
        on_missing=mutation.on_missing,
        live_marker=None
        if mutation.kind == "create"
        else soft_delete_marker(ir, mutation.target.ref.removeprefix("#/schemas/")),
        root=mutation.target.ref,
        kind=mutation.kind,
        select=[
            AssignmentPlan(field=item.field.field, source=source_plan(item.value))
            for item in mutation.select
        ],
        set=[
            AssignmentPlan(field=item.field.field, source=source_plan(item.value))
            for item in mutation.set
        ]
        + system_fills(ir, mutation),
        returning=returning,
        envelope=mutation.envelope,
        missing=None if mutation.missing is None else failure(mutation.missing.ref),
    )
