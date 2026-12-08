from __future__ import annotations

from dryv.engine.contracts.generation.migrations import StorageSnapshot
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.migrations.snapshot import storage_snapshot

_cache: tuple[DryvIR, dict[str, StorageSnapshot]] | None = None


def request_storage_snapshot(ir: DryvIR, store: str) -> StorageSnapshot:
    """The storage snapshot of one store for the IR of the request being rendered.

    Context projection asks for it once per schema per artifact, and each computation validates the whole IR,
    so the results for the IR in use are kept. This is only for projection, where the IR belongs to one
    request and is not changed while it is rendered; `storage_snapshot` itself stays uncached because callers
    such as migration planning compare snapshots of IR documents they edit in place.
    """
    global _cache
    cached = _cache
    if cached is None or cached[0] is not ir:
        cached = (ir, {})
        _cache = cached
    snapshot = cached[1].get(store)
    if snapshot is None:
        snapshot = storage_snapshot(ir, store)
        cached[1][store] = snapshot
    return snapshot
