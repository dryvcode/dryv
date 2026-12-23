"""Explicit implementation guarantees; these never supply domain behavior."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from dryv.engine.contracts.semantic.definitions.transactions import TransactionIsolation
from dryv.engine.contracts.semantic.foundation.common import ContractModel


class BackendCapabilities(ContractModel):
    backend: str = Field(pattern=r"^[a-z][a-z0-9_-]*$")
    queries: list[
        Literal[
            "fields",
            "filters",
            "relations",
            "nested",
            "counts",
            "expressions",
            "conditions",
            "text-match",
            "aggregates",
            "direct-aggregates",
            "grouping",
            "distinct",
            "list-filters",
            "page-numbers",
            "dynamic",
        ]
    ] = Field(default_factory=list)
    foreign_keys: bool = False
    index_nulls_not_distinct: bool = False
    related_filters: bool = False
    related_order: bool = False
    transactions: bool = False
    transaction_baseline: TransactionIsolation | None = None
    isolation: list[TransactionIsolation] = Field(default_factory=list)
    savepoints: bool = False
    routines: list[Literal["function", "procedure"]] = Field(default_factory=list)
    views: bool = False
    materialization: bool = False
    hook_timings: list[Literal["before", "after", "after-commit"]] = Field(default_factory=list)
    hook_coverage: list[Literal["managed-writes", "all-writes"]] = Field(default_factory=list)

    @model_validator(mode="after")
    def transaction_options(self) -> BackendCapabilities:
        if self.transactions:
            if self.transaction_baseline is None or self.transaction_baseline not in self.isolation:
                raise ValueError("transaction support requires an advertised baseline isolation")
        elif self.transaction_baseline is not None or self.isolation or self.savepoints:
            raise ValueError("transaction options require transaction support")
        return self
