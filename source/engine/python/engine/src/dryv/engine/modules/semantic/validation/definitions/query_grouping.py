"""Grouped and distinct reads: what they may select and how they relate to the root."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.queries import (
    Query,
    QueryAggregateSelection,
    QueryCountSelection,
    QueryFieldSelection,
)
from dryv.engine.modules.semantic.query_paths import resolve_query_column


def validate_grouping(ir: DryvIR, query: Query, root: str) -> None:
    """A group or distinct read selects fields, and a group also summarises each group."""
    summaries = {
        name
        for name, item in query.select.items()
        if isinstance(item, QueryCountSelection | QueryAggregateSelection) and not item.path
    }
    if not query.group_by:
        if summaries:
            raise ValueError(
                f"{', '.join(sorted(summaries))}: a count or aggregate with no relation path "
                "summarises a group, so the read needs group_by"
            )
    else:
        if query.cardinality != "many" or query.keyset is not None or query.full_text is not None:
            raise ValueError("a grouped read returns many rows and has no keyset or search")
        if query.distinct:
            raise ValueError("a grouped read is already one row per group; drop distinct")
        grouped = set()
        for column in query.group_by:
            if column.path:
                raise ValueError("a read groups by fields of its root, not of a related schema")
            _, field = resolve_query_column(ir, root, column)
            if field.sensitive:
                raise ValueError(f"sensitive field cannot be grouped: {column.field.field!r}")
            if column.field.field in grouped:
                raise ValueError(f"group_by names {column.field.field!r} twice")
            grouped.add(column.field.field)
        for name, item in query.select.items():
            if isinstance(item, QueryFieldSelection):
                if item.column.path or item.column.field.field not in grouped:
                    raise ValueError(f"{name!r} must select one of the group_by fields")
            elif name not in summaries:
                raise ValueError(f"{name!r}: a grouped read selects group fields and summaries")
        for order in query.order:
            if order.column.path or order.column.field.field not in grouped:
                raise ValueError("a grouped read orders by its group_by fields")
    if query.distinct:
        if query.cardinality != "many":
            raise ValueError("a distinct read returns many rows")
        if not all(isinstance(item, QueryFieldSelection) for item in query.select.values()):
            raise ValueError("a distinct read selects plain fields only")
        if any(
            item.column.path
            for item in query.select.values()
            if isinstance(item, QueryFieldSelection)
        ):
            raise ValueError("a distinct read selects fields of its root")
