"""Typed authored persistence transaction contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from dryv.author.contracts.behavior.operation import OperationScopeState
from dryv.author.contracts.foundation.common import CanonicalValue, DeclRef
from dryv.author.contracts.persistence.stores import StoreReferenceState


@dataclass(frozen=True, slots=True, kw_only=True)
class TransactionValueState:
    kind: Literal["input", "step", "policy", "literal", "object"]
    path: tuple[str, ...] = ()
    step: str | None = None
    policy: DeclRef | None = None
    name: str | None = None
    value: CanonicalValue = None
    fields: dict[str, TransactionValueState] | None = None


@dataclass(frozen=True, slots=True)
class TransactionFieldState:
    """A record field and the value it must equal or is given."""

    field: str
    value: TransactionValueState


@dataclass(frozen=True, slots=True, kw_only=True)
class TransactionStepState:
    name: str
    kind: Literal[
        "call",
        "evaluate",
        "require",
        "branch",
        "savepoint",
        "get",
        "create",
        "update",
        "delete",
        "emit",
    ]
    input: TransactionValueState
    operation: DeclRef | None = None
    rule: DeclRef | None = None
    failure: DeclRef | None = None
    output: DeclRef | None = None
    steps: tuple[TransactionStepState, ...] = ()
    otherwise: tuple[TransactionStepState, ...] = ()
    recover: tuple[DeclRef, ...] = ()
    target: DeclRef | None = None
    select: tuple[TransactionFieldState, ...] = ()
    set: tuple[TransactionFieldState, ...] = ()
    scope: OperationScopeState | None = None
    event: DeclRef | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TransactionQueryState:
    kind: Literal["transaction"] = "transaction"
    group: DeclRef | None
    feature: DeclRef | None
    store: StoreReferenceState
    isolation: Literal["read-committed", "repeatable-read", "serializable", "snapshot"] | None
    read_only: bool
    input: DeclRef
    output: DeclRef
    steps: tuple[TransactionStepState, ...]
    result: TransactionValueState
