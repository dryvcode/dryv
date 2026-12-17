"""Which rows a storage index covers."""

from __future__ import annotations

from dryv.engine.contracts.generation.migrations import IndexSnapshot, NullPredicateSnapshot
from dryv.engine.contracts.semantic import DryvIR, SchemaStorageIndex
from dryv.engine.modules.generation.migrations.snapshot_names import constraint_name
from dryv.engine.modules.semantic.invariant_forms import null_condition
from dryv.engine.modules.semantic.schemas import soft_delete_marker
from dryv.engine.modules.semantic.validation.definitions.schema_storage import (
    effective_storage_lookups,
)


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


def lookup_indexes(ir: DryvIR, schema: str, existing: list[IndexSnapshot]) -> list[IndexSnapshot]:
    """One index per declared lookup, over its `by` fields then its `order` fields.

    A lookup already served by an index on the same columns adds nothing. The index covers live
    records only when the schema soft-deletes, because a read never returns deleted ones.
    """

    marker = soft_delete_marker(ir, schema)
    live = None if marker is None else NullPredicateSnapshot(field=marker, is_null=True)
    served = {tuple(index.columns) for index in existing}
    created: list[IndexSnapshot] = []
    for lookup in effective_storage_lookups(ir, schema):
        columns = tuple(dict.fromkeys((*lookup.by, *lookup.order)))
        if columns in served:
            continue
        served.add(columns)
        identity = f"{schema}:lookup:{','.join(columns)}"
        if live is not None:
            identity += f":{live.field}:{live.is_null}"
        created.append(
            IndexSnapshot(
                name=constraint_name("idx", identity),
                columns=list(columns),
                unique=False,
                nulls_not_distinct=False,
                method=None,
                where=live,
            )
        )
    return created
