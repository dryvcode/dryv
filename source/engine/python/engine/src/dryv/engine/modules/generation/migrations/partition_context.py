from __future__ import annotations

from dryv.engine.contracts.generation.context.common import NameContext
from dryv.engine.contracts.generation.context.partitioning import (
    PartitionBoundContext,
    PartitionContext,
    PartitionLiteralContext,
    TablePartitionContext,
)
from dryv.engine.contracts.generation.migrations import TableSnapshot
from dryv.engine.contracts.semantic.definitions.partitioning import (
    HashPartitionBound,
    ListPartitionBound,
    PartitionScalar,
    RangePartitionBound,
)
from dryv.engine.modules.generation.context.projection.naming import NameProjector

from .partitioning import PartitionPlacement, placements


def _name(value: str) -> NameContext:
    names = NameProjector()
    return NameContext(
        raw=names.value(value, "raw"),
        local=names.value(value, "local"),
        qualified=names.value(value, "qualified"),
        camel=names.value(value, "camel"),
        pascal=names.value(value, "pascal"),
        snake=names.value(value, "snake"),
        kebab=names.value(value, "kebab"),
        constant=names.value(value, "constant"),
        title=names.value(value, "title"),
    )


def _literal(value: PartitionScalar, unbounded: str | None = None) -> PartitionLiteralContext:
    kind = (
        unbounded
        if value is None and unbounded
        else (
            "null"
            if value is None
            else "boolean"
            if isinstance(value, bool)
            else "number"
            if isinstance(value, (int, float))
            else "string"
        )
    )
    return PartitionLiteralContext(kind=kind, text="" if value is None else str(value))


def partition_context(item: PartitionPlacement) -> PartitionContext:
    bound = item.partition.bound
    nested = item.partition.partitioning
    return PartitionContext(
        parent=item.parent,
        name=item.partition.name,
        depth=item.depth,
        strategy=None if nested is None else nested.strategy,
        keys=[] if nested is None else [_name(key) for key in nested.keys],
        bound=PartitionBoundContext(
            kind=bound.kind,
            values=[_literal(value) for value in bound.values]
            if isinstance(bound, ListPartitionBound)
            else [],
            lower=[_literal(value, "minvalue") for value in bound.lower or []]
            if isinstance(bound, RangePartitionBound)
            else [],
            upper=[_literal(value, "maxvalue") for value in bound.upper or []]
            if isinstance(bound, RangePartitionBound)
            else [],
            modulus=bound.modulus if isinstance(bound, HashPartitionBound) else None,
            remainder=bound.remainder if isinstance(bound, HashPartitionBound) else None,
        ),
    )


def table_partition_context(table: TableSnapshot) -> TablePartitionContext:
    layout = table.partitioning
    if layout is None:
        raise ValueError("table is not partitioned")
    return TablePartitionContext(
        schema_ref=table.schema_ref,
        namespace=table.namespace,
        table=table.name,
        strategy=layout.strategy,
        keys=[_name(key) for key in layout.keys],
        partitions=[partition_context(item) for item in placements(layout, table.name)],
    )
