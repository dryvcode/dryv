from __future__ import annotations

from pydantic import Field, model_validator

from dryv.engine.contracts.semantic.foundation.common import ContractModel
from dryv.engine.contracts.semantic.foundation.refs import PolicyRef


class SchemaOwner(ContractModel):
    """The field saying who a record belongs to, and the policy value that must match it."""

    field: str = Field(min_length=1)
    # Absent when `field` is a relation to an owned schema, which says whose the record is.
    policy: PolicyRef | None = None
    name: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def validate_source(self) -> SchemaOwner:
        if (self.policy is None) != (self.name is None):
            raise ValueError("an owner policy and value name are declared together")
        return self
