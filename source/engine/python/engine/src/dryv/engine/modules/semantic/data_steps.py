"""A transaction data step seen as the ordinary mutation the same checks apply to."""

from __future__ import annotations

from typing import Literal

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.behavior.persistence import (
    Assignment,
    GeneratedAssignment,
    LiteralAssignment,
    Mutation,
    MutationAssignment,
    MutationSelector,
    PolicyAssignment,
)
from dryv.engine.contracts.semantic.definitions.transactions import (
    TransactionStep,
    TransactionValue,
)
from dryv.engine.contracts.semantic.foundation.refs import SchemaFieldRef
from dryv.engine.modules.semantic.schemas import soft_delete_marker


def _assigned(value: TransactionValue | GeneratedAssignment) -> Assignment:
    if isinstance(value, GeneratedAssignment):
        return value
    if value.kind == "policy":
        assert value.policy is not None and value.name is not None
        return PolicyAssignment(kind="policy", policy=value.policy, name=value.name)
    if value.kind == "literal" and value.value is not None:
        return LiteralAssignment(kind="literal", value=value.value)
    # A value known only when the transaction runs: never a trusted one.
    return GeneratedAssignment(kind="default")


def step_mutation(ir: DryvIR, step: TransactionStep) -> Mutation:
    """The write a step makes; a `get` selects like a delete. A delete of a record the schema
    marks deleted sets the marker."""

    assert step.target is not None
    name = step.target.ref.removeprefix("#/schemas/")
    marker = soft_delete_marker(ir, name)
    kind: Literal["create", "update", "delete", "soft-delete"]
    assignments = [
        MutationAssignment(
            field=SchemaFieldRef(ref=step.target.ref, field=item.field),
            value=_assigned(item.value),
        )
        for item in step.set
    ]
    if step.kind == "create":
        kind = "create"
    elif step.kind == "update":
        kind = "update"
    elif step.kind == "delete" and marker is not None:
        kind = "soft-delete"
        assignments = [
            MutationAssignment(
                field=SchemaFieldRef(ref=step.target.ref, field=marker),
                value=GeneratedAssignment(kind="now"),
            )
        ]
    else:
        kind = "delete"
    return Mutation(
        kind=kind,
        target=step.target,
        select=[
            MutationSelector(
                field=SchemaFieldRef(ref=step.target.ref, field=item.field),
                value=_assigned(item.value),
            )
            for item in step.select
        ],
        set=assignments,
        missing=step.failure,
    )
