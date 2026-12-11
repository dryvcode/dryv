"""Typed storage partition requirements; Engine owns backend validation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from dryv.author.contracts import (
    PartitionBoundState,
    PartitionScalarState,
    RangePartitionSeriesState,
    StoragePartitioningState,
)
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.persistence.partitioning import (
    default_bound,
    hash_bound,
    list_bound,
    partition,
    partition_series,
    range_bound,
)
from dryv.author.modules.persistence.partitioning import partitioning as _partitioning
from dryv.author.modules.schema.fields import FieldInfo, Schema


@dataclass(frozen=True)
class Bound:
    raw: PartitionBoundState

    @staticmethod
    def list(*values: PartitionScalarState) -> Bound:
        return Bound(list_bound(*values))

    @staticmethod
    def range(
        *,
        lower: tuple[PartitionScalarState, ...] | None = None,
        upper: tuple[PartitionScalarState, ...] | None = None,
    ) -> Bound:
        return Bound(range_bound(lower=lower, upper=upper))

    @staticmethod
    def hash(modulus: int, remainder: int) -> Bound:
        return Bound(hash_bound(modulus, remainder))

    @staticmethod
    def default() -> Bound:
        return Bound(default_bound())


@dataclass(frozen=True)
class Series:
    start: str
    end: str
    unit: Literal["day", "month", "year"]
    name: str
    step: int = 1

    def state(self) -> RangePartitionSeriesState:
        return partition_series(
            start=self.start, end=self.end, unit=self.unit, name=self.name, step=self.step
        )


@dataclass(frozen=True)
class Partition:
    name: str
    bound: Bound
    partitioning: Partitioning | None = None


class Partitioning:
    def __init__(
        self,
        *,
        strategy: Literal["list", "range", "hash"],
        keys: tuple[FieldInfo, ...],
        partitions: tuple[Partition, ...] = (),
        series: Series | None = None,
    ) -> None:
        if not keys or len({item.name for item in keys}) != len(keys):
            raise AuthoringError("Partition keys must be nonempty and unique")
        self.owner = keys[0].owner
        for field in keys:
            field.reference()
            if field.owner is not self.owner:
                raise AuthoringError("Partition keys must have one schema owner")
        self.raw = _partitioning(
            strategy=strategy,
            keys=tuple(item.name for item in keys),
            partitions=tuple(
                partition(
                    item.name,
                    item.bound.raw,
                    partitioning=None
                    if item.partitioning is None
                    else item.partitioning.state(self.owner),
                )
                for item in partitions
            ),
            series=None if series is None else series.state(),
        )

    def state(self, owner: type[Schema] | None) -> StoragePartitioningState:
        if owner is not self.owner:
            raise AuthoringError("Partitioning belongs to a different schema")
        return self.raw


__all__ = ["Bound", "Partition", "Partitioning", "Series"]
