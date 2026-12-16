"""Once a schema declares lookups, a read of it should filter by a key, an index or a lookup."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.queries import (
    Query,
    QueryComparison,
    leaf_conditions,
)
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .schema_storage import (
    effective_primary_key,
    effective_storage_indexes,
    effective_storage_lookups,
)


def warn_without_lookup(
    ir: DryvIR, name: str, query: Query, path: str
) -> list[RuntimeIRDiagnostic]:
    """Warn, for a schema that declares lookups, when no key, index or lookup of the root leads with a field the read filters by."""
    root = query.root.ref.removeprefix("#/schemas/")
    schema = ir.schemas.get(root)
    if schema is None or schema.facets is None or schema.facets.storage is None:
        return []
    lookups = effective_storage_lookups(ir, root)
    if not lookups:
        return []
    filtered = {
        item.column.field.field
        for item in leaf_conditions(query.where)
        if isinstance(item, QueryComparison) and not item.column.path
    }
    if not filtered:
        return []
    leading = {fields[0] for fields in (effective_primary_key(ir, root),) if fields}
    leading.update(index.fields[0] for index in effective_storage_indexes(ir, root))
    leading.update(lookup.by[0] for lookup in lookups)
    if leading & filtered:
        return []
    return [
        RuntimeIRDiagnostic(
            severity="warning",
            code="ir.query.no_lookup",
            message=(
                f"read {name!r} filters {root!r} by {', '.join(sorted(filtered))} but no key, "
                "index or lookup leads with one of them; declare Storage().lookup(by=...)"
            ),
            path=path,
        )
    ]
