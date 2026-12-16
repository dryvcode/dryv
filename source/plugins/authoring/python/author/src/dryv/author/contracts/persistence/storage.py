"""Typed authored persistence storage contracts."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, TypeAlias

from dryv.author.contracts.foundation.common import DeclRef
from dryv.author.contracts.persistence.stores import StoreReferenceState

IndexMethod = Literal["btree", "gist", "gin", "brin", "hash"]


@dataclass(frozen=True, slots=True, kw_only=True)
class StorageIndexState:
    nulls_not_distinct: Literal[True] | None = None
    description: str | None = None
    fields: tuple[str, ...]
    unique: Literal[True] | None = None
    name: str | None = None
    where: DeclRef | None = None
    method: IndexMethod | None = None
    operator_class: str | None = None
    text_search: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class StorageLookupState:
    description: str | None = None
    by: tuple[str, ...]
    order: tuple[str, ...] = ()


PartitionScalarState: TypeAlias = str | int | float | bool | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ListPartitionBoundState:
    kind: Literal["list"] = "list"
    values: tuple[PartitionScalarState, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class RangePartitionBoundState:
    kind: Literal["range"] = "range"
    lower: tuple[PartitionScalarState, ...] | None = None
    upper: tuple[PartitionScalarState, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class HashPartitionBoundState:
    kind: Literal["hash"] = "hash"
    modulus: int
    remainder: int


@dataclass(frozen=True, slots=True, kw_only=True)
class DefaultPartitionBoundState:
    kind: Literal["default"] = "default"


PartitionBoundState: TypeAlias = (
    ListPartitionBoundState
    | RangePartitionBoundState
    | HashPartitionBoundState
    | DefaultPartitionBoundState
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RangePartitionSeriesState:
    start: str
    end: str
    unit: Literal["day", "month", "year"]
    name: str
    step: int = 1


@dataclass(frozen=True, slots=True, kw_only=True)
class StoragePartitionState:
    name: str
    bound: PartitionBoundState
    partitioning: StoragePartitioningState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class StoragePartitioningState:
    strategy: Literal["list", "range", "hash"]
    keys: tuple[str, ...]
    partitions: tuple[StoragePartitionState, ...]
    series: RangePartitionSeriesState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class StorageConstraintState:
    name: str
    kind: Literal["references", "same-as", "acyclic", "no-overlap"]
    description: str | None = None
    fields: tuple[str, ...] = ()
    target: DeclRef | None = None
    target_fields: tuple[str, ...] = ()
    field: str | None = None
    match: tuple[str, ...] = ()
    scope: tuple[str, ...] = ()
    start: str | None = None
    end: str | None = None
    where: DeclRef | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ChangeBindingState:
    source: Literal["current", "previous", "change-id"]
    path: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class StorageHookState:
    name: str
    event: Literal["insert", "update", "delete"]
    timing: Literal["before", "after", "after-commit"]
    coverage: Literal["managed-writes", "all-writes"]
    operation: DeclRef
    inputs: Mapping[str, ChangeBindingState]


@dataclass(frozen=True, slots=True, kw_only=True)
class StorageState:
    hooks: tuple[StorageHookState, ...] = ()
    constraints: tuple[StorageConstraintState, ...] | None = None
    partitioning: StoragePartitioningState | None = None
    store: StoreReferenceState | None = None
    name: str | None = None
    renamed_from: str | None = None
    namespace: str | None = None
    kind: Literal["persistent", "volatile"] = "persistent"
    primary_key: tuple[str, ...] | None = None
    indexes: tuple[StorageIndexState, ...] | None = None
    lookups: tuple[StorageLookupState, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class StorageViewState:
    lifecycle: Literal["migrations", "objects"] = "migrations"
    query: DeclRef
    namespace: str | None = None
    materialized: Literal[True] | None = None
