from __future__ import annotations

from dryv.engine.contracts.generation.context.persistence import (
    AssignmentPlan,
    SourcePlan,
)
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.behavior.persistence import (
    Assignment,
    IncrementAssignment,
    InputAssignment,
    LiteralAssignment,
    Mutation,
    PolicyAssignment,
)
from dryv.engine.contracts.semantic.foundation.common import CanonicalValue
from dryv.engine.modules.semantic.schemas import (
    effective_fields,
)
from dryv.engine.modules.semantic.system_columns import system_fill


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
