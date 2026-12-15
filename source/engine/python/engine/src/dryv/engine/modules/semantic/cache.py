"""Resolve cache dependencies without inferring the behavior of custom code."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR, Operation
from dryv.engine.contracts.semantic.definitions.queries import Query
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.modules.semantic.schemas import effective_storage_store


def _stores(ir: DryvIR, operation: Operation, *, writes: bool) -> set[str | None]:
    effects = operation.effects
    stores: set[str | None] = set()
    if effects is not None:
        stores.update(ref.ref for ref in (effects.writes if writes else effects.reads))
    query = (
        ir.queries.get(operation.query.query.ref.removeprefix("#/queries/"))
        if operation.query
        else None
    )
    if isinstance(query, TransactionQuery) and (not writes or not query.read_only):
        stores.add(query.store.ref)
    target = None
    if writes and operation.mutation is not None:
        target = operation.mutation.target
    elif not writes and isinstance(query, Query):
        target = query.root
    if target is not None:
        store = effective_storage_store(ir, target.ref.removeprefix("#/schemas/"))
        stores.add(None if store is None else f"#/stores/{store}")
    return stores


def invalidated_reads(ir: DryvIR, operation: Operation) -> list[str]:
    """A declared write clears cached reads of the store, including joins and cascades.

    An unknown store is never proof of isolation. A handwritten mutation with
    no declared effects must list its affected reads explicitly.
    """
    refs = {item.ref for item in operation.execution.invalidates}
    writes = _stores(ir, operation, writes=True)
    if writes:
        for name, candidate in ir.operations.items():
            if candidate.execution.cache is None:
                continue
            reads = _stores(ir, candidate, writes=False)
            if not reads or None in reads or None in writes or writes & reads:
                refs.add(f"#/operations/{name}")
    return sorted(refs)
