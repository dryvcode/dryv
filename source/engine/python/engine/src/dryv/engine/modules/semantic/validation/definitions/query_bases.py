"""Read bases: one abstract parent over the same root, no cycles, never bound or selected from."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.query_bases import query_name, reads
from dryv.engine.modules.semantic.validation.common import _child, _error
from dryv.engine.modules.semantic.validation.definitions.scope_bases import walk_parents
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def validate_query_bases(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    items = reads(ir)
    diagnostics = walk_parents(items, "queries", "query", query_name)
    abstract = {f"#/queries/{name}" for name, item in items.items() if item.abstract}
    for name, query in items.items():
        parent = None if query.extends is None else items.get(query_name(query.extends.ref) or "")
        if parent is not None and parent.root != query.root:
            diagnostics.append(
                _error(
                    "ir.query.base_root",
                    f"{name!r} reads {query.root.ref!r} but its base reads {parent.root.ref!r}",
                    _child("#/queries", name, "extends"),
                )
            )
    for name, operation in ir.operations.items():
        if operation.query is not None and operation.query.query.ref in abstract:
            diagnostics.append(
                _error(
                    "ir.query.base_used",
                    f"{name!r} is bound to abstract read {operation.query.query.ref!r}",
                    _child("#/operations", name, "query"),
                )
            )
    for name, schema in ir.schemas.items():
        if schema.from_query is not None and schema.from_query.query.ref in abstract:
            diagnostics.append(
                _error(
                    "ir.query.base_used",
                    f"{name!r} takes its shape from abstract read {schema.from_query.query.ref!r}",
                    _child("#/schemas", name, "from_query"),
                )
            )
    return diagnostics
