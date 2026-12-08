from __future__ import annotations

from pydantic import Field, field_validator

from dryv.engine.contracts.semantic.foundation.common import ContractModel
from dryv.engine.contracts.semantic.foundation.refs import StoreRef, WorkflowRef


class ExecutionStorage(ContractModel):
    namespace: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]*$")

    @field_validator("namespace")
    @classmethod
    def reserved(cls, value: str) -> str:
        if value == "_dryv" or value.startswith("pg_"):
            raise ValueError("execution namespace is reserved")
        return value


class ApplicationExecution(ContractModel):
    store: StoreRef
    workflows: list[WorkflowRef] = Field(default_factory=list)
