from __future__ import annotations

from dryv.engine.contracts.generation.migrations import MigrationChange, TableSnapshot
from dryv.engine.contracts.semantic.definitions.partitioning import DefaultPartitionBound

from .partitioning import PartitionPlacement, placements
from .snapshot import content_digest


def _signature(item: PartitionPlacement) -> object:
    nested = item.partition.partitioning
    return (
        item.parent,
        item.partition.bound,
        None if nested is None else (nested.strategy, nested.keys),
    )


def partition_changes(
    old: TableSnapshot | None,
    new: TableSnapshot,
    has_rows: bool = False,
    partition_rows: dict[str, bool] | None = None,
) -> list[MigrationChange]:
    previous = None if old is None else old.partitioning
    desired = new.partitioning
    if previous == desired:
        return []
    before = (
        {}
        if previous is None
        else {item.partition.name: item for item in placements(previous, new.name)}
    )
    after = (
        {}
        if desired is None
        else {item.partition.name: item for item in placements(desired, new.name)}
    )
    unsafe = old is not None and (
        previous is None
        or desired is None
        or (previous.strategy, previous.keys) != (desired.strategy, desired.keys)
        or bool(before.keys() - after.keys())
        or any(
            _signature(before[name]) != _signature(after[name])
            for name in before.keys() & after.keys()
        )
    )
    if unsafe:
        return [
            MigrationChange(
                id=content_digest({"kind": "change-partitioning", "schema": new.schema_ref})[7:31],
                kind="change-partitioning",
                namespace=new.namespace,
                table=new.name,
                definition=new,
                intervention_required=True,
                reason="changing partition keys, bounds or removing partitions requires a reviewed data-preserving migration",
            )
        ]
    defaults = {
        item.parent: item.partition.name
        for item in before.values()
        if isinstance(item.partition.bound, DefaultPartitionBound)
    }
    result = []
    for name in sorted(after.keys() - before.keys()):
        item = after[name]
        needs_move = (
            has_rows
            and item.parent in defaults
            and (partition_rows or {}).get(defaults[item.parent], True)
        )
        result.append(
            MigrationChange(
                id=content_digest(
                    {"kind": "create-partition", "schema": new.schema_ref, "name": name}
                )[7:31],
                kind="create-partition",
                namespace=new.namespace,
                table=item.parent,
                definition=new,
                partition=item.partition,
                partition_depth=item.depth,
                intervention_required=needs_move,
                reason="the default partition may contain matching rows; provide verified relocation SQL"
                if needs_move
                else None,
            )
        )
    return result
