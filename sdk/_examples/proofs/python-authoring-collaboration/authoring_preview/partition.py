"""Typed storage partition requirements; Engine owns backend validation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import dryv_author as author
from dryv_author.state import (
    PartitionBoundState,
    PartitionScalarState,
    RangePartitionSeriesState,
    StoragePartitioningState,
)

from .foundation import FieldInfo, Schema


@dataclass(frozen=True)
class Bound:
    raw: PartitionBoundState

    @staticmethod
    def list(*values: PartitionScalarState) -> Bound:
        return Bound(author.list_bound(*values))

    @staticmethod
    def range(
        *,
        lower: tuple[PartitionScalarState, ...] | None = None,
        upper: tuple[PartitionScalarState, ...] | None = None,
    ) -> Bound:
        return Bound(author.range_bound(lower=lower, upper=upper))

    @staticmethod
    def hash(modulus: int, remainder: int) -> Bound:
        return Bound(author.hash_bound(modulus, remainder))

    @staticmethod
    def default() -> Bound:
        return Bound(author.default_bound())


@dataclass(frozen=True)
class Series:
    start: str
    end: str
    unit: Literal["day", "month", "year"]
    name: str
    step: int = 1

    def state(self) -> RangePartitionSeriesState:
        return author.partition_series(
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
            raise author.AuthoringError("Partition keys must be nonempty and unique")
        self.owner = keys[0].owner
        for field in keys:
            field.reference()
            if field.owner is not self.owner:
                raise author.AuthoringError("Partition keys must have one schema owner")
        self.raw = author.partitioning(
            strategy=strategy,
            keys=tuple(item.name for item in keys),
            partitions=tuple(
                author.partition(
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
            raise author.AuthoringError("Partitioning belongs to a different schema")
        return self.raw


__all__ = ["Bound", "Partition", "Partitioning", "Series"]
