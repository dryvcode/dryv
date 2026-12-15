"""The joins a relation path takes from a root schema."""

from __future__ import annotations

from dryv.engine.contracts.generation.context.persistence import JoinPairPlan, PathStepPlan
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.queries import QueryRelation
from dryv.engine.modules.semantic.schemas import effective_field, effective_fields
from dryv.engine.modules.semantic.validation.definitions.schema_storage import (
    effective_storage_constraints,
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
        owner_fields = dict(effective_fields(ir, owner))
        pairs: set[tuple[str, str]] = set()
        for constraint in effective_storage_constraints(ir, owner):
            if (
                constraint.kind == "same-as"
                and constraint.field == step.field.field
                and target == owner
            ):
                candidates = [(name, name) for name in constraint.match]
            elif (
                constraint.kind == "references"
                and constraint.target is not None
                and constraint.target.ref == relation.target.ref
                and step.field.field in constraint.fields
                and constraint.target_fields[constraint.fields.index(step.field.field)]
                == relation.target.field
            ):
                candidates = [
                    (left, right)
                    for left, right in zip(constraint.fields, constraint.target_fields, strict=True)
                    if left != step.field.field
                ]
            else:
                continue
            if all(
                not owner_fields[left].optional and not owner_fields[left].nullable
                for left, _ in candidates
            ):
                pairs.update(candidates)
        steps.append(
            PathStepPlan(
                matches=[
                    JoinPairPlan(
                        source_field=right if reverse else left,
                        target_field=left if reverse else right,
                    )
                    for left, right in sorted(pairs)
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
