"""The joins a relation path takes from a root schema."""

from __future__ import annotations

from dryv.engine.contracts.generation.context.persistence import JoinPairPlan, PathStepPlan
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.queries import QueryRelation
from dryv.engine.modules.semantic.schemas import effective_field
from dryv.engine.modules.semantic.validation.definitions.schema_storage import (
    relation_key_pairs,
)


def path_plan(ir: DryvIR, root: str, path: list[QueryRelation]) -> list[PathStepPlan]:
    steps: list[PathStepPlan] = []
    current = root
    for step in path:
        owner = step.field.ref.removeprefix("#/schemas/")
        field = effective_field(ir, owner, step.field.field)
        assert field is not None and field.relation is not None
        relation = field.relation
        target = relation.target.ref.removeprefix("#/schemas/")
        reverse = step.direction == "reverse"
        destination = owner if reverse else target
        pairs = relation_key_pairs(ir, owner, step.field.field)
        steps.append(
            PathStepPlan(
                matches=[
                    JoinPairPlan(
                        source_field=right if reverse else left,
                        target_field=left if reverse else right,
                    )
                    for left, right in pairs[1:]
                ],
                source=f"#/schemas/{current}",
                target=f"#/schemas/{destination}",
                source_field=relation.target.field if reverse else step.field.field,
                target_field=step.field.field if reverse else relation.target.field,
                many=reverse and relation.cardinality == "many-to-one",
                nullable=reverse
                or relation.enforcement == "reference"
                or bool(field.nullable or field.optional),
            )
        )
        current = destination
    return steps
