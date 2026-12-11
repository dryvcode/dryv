"""Canonical PostgreSQL partition declarations on schema storage facets."""

from __future__ import annotations

import math
from string import Formatter
from typing import Annotated, Literal, Self

from pydantic import (
    Field,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

from dryv.engine.contracts.semantic.foundation.common import ContractModel

PartitionScalar = str | int | float | bool | None
PartitionName = Annotated[str, Field(pattern=r"^[a-z_][a-z0-9_]*$", max_length=63)]


class ListPartitionBound(ContractModel):
    kind: Literal["list"] = "list"
    values: list[PartitionScalar] = Field(min_length=1)


class RangePartitionBound(ContractModel):
    kind: Literal["range"] = "range"
    lower: list[PartitionScalar] | None = None
    upper: list[PartitionScalar] | None = None


class HashPartitionBound(ContractModel):
    kind: Literal["hash"] = "hash"
    modulus: int = Field(ge=1, le=1024)
    remainder: int = Field(ge=0)

    @model_validator(mode="after")
    def remainder_fits(self) -> Self:
        if self.remainder >= self.modulus:
            raise ValueError("hash remainder must be less than modulus")
        return self


class DefaultPartitionBound(ContractModel):
    kind: Literal["default"] = "default"


PartitionBound = Annotated[
    ListPartitionBound | RangePartitionBound | HashPartitionBound | DefaultPartitionBound,
    Field(discriminator="kind"),
]


class RangePartitionSeries(ContractModel):
    """An explicit bounded calendar interval; never depends on a clock."""

    start: str
    end: str
    unit: Literal["day", "month", "year"]
    step: int = Field(default=1, ge=1, le=366)
    name: str = Field(min_length=1)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        for _, field, spec, conversion in Formatter().parse(value):
            if field is not None and (field not in {"year", "month", "day"} or spec or conversion):
                raise ValueError("series names allow only {year}, {month} and {day} placeholders")
        return value


class PostgresPartition(ContractModel):
    name: PartitionName
    bound: PartitionBound
    partitioning: PostgresPartitioning | None = None


class PostgresPartitioning(ContractModel):
    strategy: Literal["list", "range", "hash"]
    keys: list[str] = Field(min_length=1, max_length=32)
    partitions: list[PostgresPartition] = Field(default_factory=list, max_length=1024)
    series: RangePartitionSeries | None = None

    @field_validator("keys")
    @classmethod
    def validate_keys(cls, values: list[str]) -> list[str]:
        if any(not value for value in values) or len(set(values)) != len(values):
            raise ValueError("partition keys must be nonempty and unique")
        return values

    @field_validator("partitions")
    @classmethod
    def canonical_order(cls, values: list[PostgresPartition]) -> list[PostgresPartition]:
        if len({item.name for item in values}) != len(values):
            raise ValueError("partition names must be unique")
        return sorted(values, key=lambda item: item.name)

    @model_serializer(mode="wrap")
    def omit_series(self, handler: SerializerFunctionWrapHandler) -> object:
        value = handler(self)
        if self.series is None:
            value.pop("series", None)
        return value

    @model_validator(mode="after")
    def matching_bounds(self) -> Self:
        if not self.partitions and self.series is None:
            raise ValueError("partition layouts require partitions or a bounded series")
        if self.strategy == "list" and len(self.keys) != 1:
            raise ValueError("PostgreSQL LIST partitioning requires exactly one key")
        if self.series is not None and (self.strategy != "range" or len(self.keys) != 1):
            raise ValueError("calendar series require single-key RANGE partitioning")
        defaults = 0
        listed: set[tuple[type, PartitionScalar]] = set()
        hashes: list[tuple[int, int]] = []
        for partition in self.partitions:
            bound = partition.bound
            if bound.kind == "default":
                defaults += 1
                if self.strategy == "hash":
                    raise ValueError("hash partitioning has no default partition")
            elif bound.kind != self.strategy:
                raise ValueError("partition bound must match its parent's strategy")
            if isinstance(bound, ListPartitionBound):
                for value in bound.values:
                    if isinstance(value, float) and not math.isfinite(value):
                        raise ValueError("partition values must be finite")
                    identity = (type(value), value)
                    if identity in listed:
                        raise ValueError("list partition values must not overlap")
                    listed.add(identity)
            elif isinstance(bound, RangePartitionBound):
                for endpoint in (bound.lower, bound.upper):
                    if endpoint is not None and len(endpoint) != len(self.keys):
                        raise ValueError("range bound arity must match partition keys")
                    if endpoint is not None and None in endpoint:
                        position = endpoint.index(None)
                        if any(value is not None for value in endpoint[position:]):
                            raise ValueError("unbounded range components must form a suffix")
            elif isinstance(bound, HashPartitionBound):
                for modulus, remainder in hashes:
                    if max(modulus, bound.modulus) % min(modulus, bound.modulus):
                        raise ValueError("hash moduli must divide the greatest modulus")
                    if (remainder - bound.remainder) % math.gcd(modulus, bound.modulus) == 0:
                        raise ValueError("hash partitions must not overlap")
                hashes.append((bound.modulus, bound.remainder))
        if defaults > 1:
            raise ValueError("only one default partition is allowed")
        return self


PostgresPartition.model_rebuild()
