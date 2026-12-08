"""Storage change hooks reuse typed operations and declare their actual boundary."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from dryv.engine.contracts.semantic.foundation.common import ContractModel
from dryv.engine.contracts.semantic.foundation.refs import OperationRef


class ChangeBinding(ContractModel):
    source: Literal["current", "previous", "change-id"]
    path: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def change_identity(self) -> ChangeBinding:
        if self.source == "change-id" and self.path:
            raise ValueError("change identity cannot dereference fields")
        return self


class StorageHook(ContractModel):
    name: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]*$")
    event: Literal["insert", "update", "delete"]
    timing: Literal["before", "after", "after-commit"]
    coverage: Literal["managed-writes", "all-writes"]
    operation: OperationRef
    inputs: dict[str, ChangeBinding]

    @model_validator(mode="after")
    def available_rows(self) -> StorageHook:
        unavailable = (
            "previous" if self.event == "insert" else "current" if self.event == "delete" else None
        )
        if any(binding.source == unavailable for binding in self.inputs.values()):
            raise ValueError("hook binding reads a row unavailable for its change event")
        return self
