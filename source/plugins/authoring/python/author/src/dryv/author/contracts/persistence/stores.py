"""Typed authored persistence stores contracts."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True, kw_only=True)
class StoreReferenceState:
    ref: str = field(metadata={"key": "$ref"})


@dataclass(frozen=True, slots=True, kw_only=True)
class StoreState:
    execution: ExecutionStorageState | None = None
    namespace_descriptions: dict[str, str] | None = None
    extensions: tuple[str, ...] | None = None
    description: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class StoreAccessState:
    store: StoreReferenceState
    read: bool = True
    write: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class ExecutionStorageState:
    namespace: str
