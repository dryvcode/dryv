"""Which rows a query's criteria identify, and what its unsent filters may mean."""

from __future__ import annotations

from collections.abc import Sequence

from dryv.engine.contracts.semantic import DryvIR, SchemaStorageIndex
from dryv.engine.contracts.semantic.definitions.queries import (
    Query,
    QueryAggregateSelection,
    QueryComparison,
    QueryCountSelection,
    QueryExistsSelection,
    QueryNullCheck,
    QueryParameter,
    QueryPredicate,
)
from dryv.engine.modules.semantic.invariant_forms import IndexCondition, index_conditions
from dryv.engine.modules.semantic.query_paths import resolve_query_column
from dryv.engine.modules.semantic.schemas import soft_delete_marker

from .schema_storage import effective_primary_key, effective_storage_indexes


def _index_applies(ir: DryvIR, index: SchemaStorageIndex, where: Sequence[QueryPredicate]) -> bool:
    """A unique index guarantees one row per key only for the rows its condition covers.

    A partial index therefore identifies a row when the query itself restricts to those rows.
    """
    if index.where is None:
        return True
    conditions = index_conditions(ir, index.where)

    def proves(term: IndexCondition, predicate: QueryPredicate) -> bool:
        if not isinstance(predicate, (QueryNullCheck, QueryComparison)):
            return False
        if predicate.column.path or predicate.column.field.field != term.field:
            return False
        if isinstance(predicate, QueryNullCheck):
            return term.value is None and predicate.is_null == term.equal
        return (
            term.value is not None
            and predicate.constant is term.value
            and predicate.operator == ("equal" if term.equal else "not-equal")
        )

    return bool(conditions) and all(
        any(proves(term, item) for item in where) for term in conditions
    )


def unique_sets(
    ir: DryvIR, schema: str, where: Sequence[QueryPredicate] = (), include_deleted: bool = False
) -> tuple[frozenset[str], ...]:
    key = effective_primary_key(ir, schema)
    if include_deleted and soft_delete_marker(ir, schema) is not None:
        # Deleted records may repeat any unique value except the primary key.
        return () if key is None else (frozenset(key),)
    unique = tuple(
        frozenset(index.fields)
        for index in effective_storage_indexes(ir, schema)
        if index.unique and _index_applies(ir, index, where)
    )
    return unique if key is None else (frozenset(key), *unique)


def validate_absent(
    ir: DryvIR, query: Query, root: str, name: str, parameter: QueryParameter
) -> None:
    if not parameter.optional:
        raise ValueError(f"only an optional parameter chooses what absence means: {name!r}")
    paging: set[str] = set()
    if query.keyset is not None:
        paging = {query.keyset.after, query.keyset.limit}
    if query.page is not None:
        paging = {query.page.limit, query.page.offset}
    if query.pages is not None:
        paging = {query.pages.page, query.pages.size}
    if name in paging:
        raise ValueError(f"paging parameter {name!r} cannot choose what absence means")
    if parameter.absent != "empty":
        return
    uses = [
        item for item in query.where if isinstance(item, QueryComparison) and item.parameter == name
    ]
    nested = [
        item
        for selection in query.select.values()
        if isinstance(
            selection, QueryCountSelection | QueryAggregateSelection | QueryExistsSelection
        )
        for item in selection.where
        if isinstance(item, QueryComparison) and item.parameter == name
    ]
    if nested or not uses:
        raise ValueError(f"absent 'empty' needs {name!r} to filter the query's own records")
    for item in uses:
        _, field = resolve_query_column(ir, root, item.column)
        if item.operator != "equal" or not field.nullable:
            raise ValueError(f"absent 'empty' needs an equality on a nullable column: {name!r}")
