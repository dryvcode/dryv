"""Which rows a storage index covers."""

from __future__ import annotations

from dryv.engine.contracts.generation.migrations import NullPredicateSnapshot
from dryv.engine.contracts.semantic import DryvIR, SchemaStorageIndex
from dryv.engine.modules.semantic.invariant_forms import null_condition
from dryv.engine.modules.semantic.schemas import soft_delete_marker


def index_predicate(
    ir: DryvIR, schema: str, index: SchemaStorageIndex
) -> NullPredicateSnapshot | None:
    """A unique index also leaves out deleted records. Raises when no predicate can say it."""

    label = f"{schema}: partial index {index.name or index.fields}"
    predicate = None
    if index.where is not None:
        condition = null_condition(ir, index.where)
        if condition is None:
            raise ValueError(f"{label} requires a reviewed predicate mapping")
        predicate = NullPredicateSnapshot(field=condition[0], is_null=condition[1])
    marker = soft_delete_marker(ir, schema) if index.unique else None
    if marker is None:
        return predicate
    live = NullPredicateSnapshot(field=marker, is_null=True)
    if predicate not in (None, live):
        raise ValueError(f"{schema}: a unique rule cannot combine its condition with soft delete")
    return live
