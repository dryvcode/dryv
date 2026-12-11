from __future__ import annotations

from dataclasses import dataclass

from dryv.engine.contracts.generation.migrations import StorageSnapshot, TableSnapshot
from dryv.engine.contracts.semantic.definitions.partitioning import (
    PostgresPartition,
    PostgresPartitioning,
)
from dryv.engine.modules.semantic.storage_partitioning import (
    PartitionColumn,
    layout_keys,
    normalize_partitioning,
)


@dataclass(frozen=True)
class PartitionPlacement:
    parent: str
    partition: PostgresPartition
    depth: int


def placements(
    layout: PostgresPartitioning, parent: str, depth: int = 0
) -> list[PartitionPlacement]:
    if depth >= 4:
        raise ValueError("partition layouts may have at most four levels")
    result = []
    for partition in layout.partitions:
        result.append(PartitionPlacement(parent, partition, depth))
        if partition.partitioning is not None:
            result.extend(placements(partition.partitioning, partition.name, depth + 1))
    if len(result) > 1024:
        raise ValueError("a table layout may contain at most 1024 partitions")
    return result


def apply_partitioning(
    snapshot: StorageSnapshot, policies: dict[str, PostgresPartitioning]
) -> StorageSnapshot:
    tables: list[TableSnapshot] = []
    known = {table.schema_ref.removeprefix("#/schemas/") for table in snapshot.tables}
    if policies.keys() - known:
        raise ValueError(
            f"partition policies select undefined or wrong-store schemas: {sorted(policies.keys() - known)}"
        )
    names = {(table.namespace, table.name) for table in snapshot.tables}
    names.update(
        (table.namespace, index.name) for table in snapshot.tables for index in table.indexes
    )
    names.update((view.namespace, view.name) for view in snapshot.views)
    for table in snapshot.tables:
        layout = policies.get(table.schema_ref.removeprefix("#/schemas/"))
        if layout is None:
            tables.append(table)
            continue
        # Check structural limits before recursive normalization.
        placements(layout, table.name)
        normalized = normalize_partitioning(
            layout,
            [
                PartitionColumn(
                    column.name, column.type, column.nullable, column.generated is not None
                )
                for column in table.columns
            ],
        )
        for placement in placements(normalized, table.name):
            identity = (table.namespace, placement.partition.name)
            if identity in names:
                raise ValueError(f"partition name conflicts with a relation: {identity}")
            names.add(identity)
        keys = layout_keys(normalized)
        if table.primary_key and not keys.issubset(table.primary_key):
            raise ValueError(
                f"{table.schema_ref}: primary key must include partition keys {sorted(keys)}"
            )
        for index in table.indexes:
            if index.unique and not keys.issubset(index.columns):
                raise ValueError(
                    f"{table.schema_ref}: unique index {index.name} must include partition keys {sorted(keys)}"
                )
        tables.append(table.model_copy(update={"partitioning": normalized}))
    targets = {(table.namespace, table.name): table for table in tables}
    for table in tables:
        for foreign in table.foreign_keys:
            target = targets.get((foreign.target_namespace, foreign.target_table))
            if (
                target is not None
                and target.partitioning is not None
                and not layout_keys(target.partitioning).issubset(foreign.target_columns)
            ):
                raise ValueError(
                    f"{table.schema_ref}: foreign key {foreign.name} omits target partition keys"
                )
    return snapshot.model_copy(update={"tables": tables})
