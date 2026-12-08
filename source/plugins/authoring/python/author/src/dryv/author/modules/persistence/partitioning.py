"""Typed schema storage partition declarations; validation belongs to Runtime."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from dryv.author.contracts import (
    DefaultPartitionBoundState,
    HashPartitionBoundState,
    ListPartitionBoundState,
    PartitionBoundState,
    PartitionScalarState,
    RangePartitionBoundState,
    RangePartitionSeriesState,
    StoragePartitioningState,
    StoragePartitionState,
)


def partitioning(
    *,
    strategy: Literal["list", "range", "hash"],
    keys: Sequence[str],
    partitions: Sequence[StoragePartitionState] = (),
    series: RangePartitionSeriesState | None = None,
) -> StoragePartitioningState:
    return StoragePartitioningState(
        strategy=strategy, keys=tuple(keys), partitions=tuple(partitions), series=series
    )


def partition(
    name: str, bound: PartitionBoundState, *, partitioning: StoragePartitioningState | None = None
) -> StoragePartitionState:
    return StoragePartitionState(name=name, bound=bound, partitioning=partitioning)


def list_bound(*values: PartitionScalarState) -> ListPartitionBoundState:
    return ListPartitionBoundState(values=values)


def range_bound(
    *,
    lower: Sequence[PartitionScalarState] | None = None,
    upper: Sequence[PartitionScalarState] | None = None,
) -> RangePartitionBoundState:
    return RangePartitionBoundState(
        lower=None if lower is None else tuple(lower), upper=None if upper is None else tuple(upper)
    )


def hash_bound(modulus: int, remainder: int) -> HashPartitionBoundState:
    return HashPartitionBoundState(modulus=modulus, remainder=remainder)


def default_bound() -> DefaultPartitionBoundState:
    return DefaultPartitionBoundState()


def partition_series(
    *, start: str, end: str, unit: Literal["day", "month", "year"], name: str, step: int = 1
) -> RangePartitionSeriesState:
    return RangePartitionSeriesState(start=start, end=end, unit=unit, name=name, step=step)
