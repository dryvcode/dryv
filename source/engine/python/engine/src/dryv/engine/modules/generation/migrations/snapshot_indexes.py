"""Derive one search index per distinct ordered set of fields on each entity."""

from __future__ import annotations

from dryv.engine.contracts.generation.migrations import IndexSnapshot
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.queries import Query

from .snapshot_names import constraint_name


def full_text_indexes(ir: DryvIR) -> dict[str, list[IndexSnapshot]]:
    by_schema: dict[str, set[tuple[str, ...]]] = {}
    for query in ir.queries.values():
        if isinstance(query, Query) and query.full_text is not None:
            name = query.root.ref.removeprefix("#/schemas/")
            fields = tuple(field.field for field in query.full_text.fields)
            by_schema.setdefault(name, set()).add(fields)
    return {
        name: [
            IndexSnapshot(
                name=constraint_name("idx", f"{name}:full-text:{','.join(columns)}"),
                columns=list(columns),
                full_text=True,
            )
            for columns in sorted(groups)
        ]
        for name, groups in by_schema.items()
    }
