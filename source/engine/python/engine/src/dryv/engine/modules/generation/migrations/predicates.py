"""Which rows a storage index covers."""

from __future__ import annotations

from dryv.engine.contracts.generation.migrations import (
    IndexPredicateSnapshot,
    IndexSnapshot,
    IndexTermSnapshot,
)
from dryv.engine.contracts.semantic import BooleanProperty, DryvIR, SchemaStorageIndex
from dryv.engine.modules.generation.migrations.snapshot_names import constraint_name
from dryv.engine.modules.semantic.invariant_forms import index_conditions
from dryv.engine.modules.semantic.schemas import effective_field, soft_delete_marker
from dryv.engine.modules.semantic.validation.definitions.schema_storage import (
    effective_storage_lookups,
)


def index_predicate(
    ir: DryvIR, schema: str, index: SchemaStorageIndex
) -> IndexPredicateSnapshot | None:
    """A unique index also leaves out deleted records. Raises when no predicate can say it."""

    label = f"{schema}: partial index {index.name or index.fields}"
    terms: list[IndexTermSnapshot] = []
    if index.where is not None:
        conditions = index_conditions(ir, index.where)
        if not conditions:
            raise ValueError(f"{label} requires a reviewed predicate mapping")
        for condition in conditions:
            if condition.value is None:
                term = IndexTermSnapshot(field=condition.field, is_null=condition.equal)
            else:
                field = effective_field(ir, schema, condition.field)
                ref = None if field is None else field.ref
                if (
                    not ref
                    or not ref.startswith("#/properties/primitives/")
                    or not isinstance(
                        ir.properties.primitives.get(ref.removeprefix("#/properties/primitives/")),
                        BooleanProperty,
                    )
                ):
                    raise ValueError(f"{label} requires a boolean field at {condition.field}")
                term = IndexTermSnapshot(
                    field=condition.field, boolean=condition.value, negated=not condition.equal
                )
            if term not in terms:
                terms.append(term)
    marker = soft_delete_marker(ir, schema) if index.unique else None
    if marker is not None:
        live = IndexTermSnapshot(field=marker, is_null=True)
        if any(item.field == marker and item != live for item in terms):
            raise ValueError(f"{label} contradicts the live row requirement")
        if live not in terms:
            terms.append(live)
    if not terms:
        return None
    first = terms[0]
    return IndexPredicateSnapshot(
        field=first.field,
        is_null=first.is_null,
        boolean=first.boolean,
        negated=first.negated,
        additional=terms[1:],
    )


def lookup_indexes(ir: DryvIR, schema: str, existing: list[IndexSnapshot]) -> list[IndexSnapshot]:
    """One index per declared lookup, over its `by` fields then its `order` fields.

    A lookup already served by an index on the same columns adds nothing. The index covers live
    records only when the schema soft-deletes, because a read never returns deleted ones.
    """

    marker = soft_delete_marker(ir, schema)
    live = None if marker is None else IndexPredicateSnapshot(field=marker, is_null=True)
    served = {
        tuple(index.columns) for index in existing if index.where is None or index.where == live
    }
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
