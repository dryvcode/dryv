from __future__ import annotations

from dryv.engine.contracts.generation.context.persistence import PersistencePlan, SelectionPlan

from .behavior_base import _object
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
)


def persistence_selections(plan: PersistencePlan) -> ProjectedCollection:
    """Preorder identities remove template recursion and arbitrary expansion limits."""
    result: list[ProjectedObject] = []

    def visit(items: list[SelectionPlan], parent: int | None, source: str) -> None:
        for item in items:
            index = len(result)
            path = item.path if item.column is None else item.column.path
            target = path[-1].target if path else source
            values: list[tuple[str, str | int | bool | None]] = [
                ("index", index),
                ("parent", parent),
                ("name", item.name),
                ("kind", item.kind),
                ("field", None if item.column is None else item.column.field),
                ("source", source),
                ("target", target),
                ("many", any(step.many for step in path)),
            ]
            result.append(
                _object(
                    [
                        ProjectedField(
                            key, ProjectedNull() if value is None else ProjectedScalar(value)
                        )
                        for key, value in values
                    ]
                )
            )
            visit(item.select, index, target)

    if plan.read is not None:
        visit(plan.read.select, None, plan.read.root)
    elif plan.write is not None:
        visit(plan.write.returning or [], None, plan.write.root)
    return ProjectedCollection(tuple(result))
