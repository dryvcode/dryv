"""Portable, explicit sources for durable event payloads."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, ValidationInfo, field_validator, model_validator

from dryv.engine.contracts.semantic.foundation.common import CanonicalValue, ContractModel
from dryv.engine.contracts.semantic.foundation.refs import EventRef, PolicyRef


class ExecutionValue(ContractModel):
    kind: Literal["input", "output", "policy", "literal", "object"]
    path: list[str] = Field(default_factory=list)
    policy: PolicyRef | None = None
    name: str | None = None
    value: CanonicalValue | None = None
    fields: dict[str, ExecutionValue] = Field(default_factory=dict)

    @field_validator("value", mode="before")
    @classmethod
    def literal_value(cls, value: object, info: ValidationInfo) -> object:
        return (
            CanonicalValue.model_validate(value)
            if info.data.get("kind") == "literal" and not isinstance(value, CanonicalValue)
            else value
        )

    @model_validator(mode="after")
    def shape(self) -> ExecutionValue:
        if self.kind == "policy" and (self.policy is None or not self.name):
            raise ValueError("policy payload sources require policy and provided name")
        if self.kind != "policy" and (self.policy is not None or self.name is not None):
            raise ValueError("policy/name belong only to policy sources")
        if self.kind == "literal" and self.value is None:
            raise ValueError("literal sources require a canonical value, including explicit null")
        if self.kind != "literal" and self.value is not None:
            raise ValueError("value belongs only to literal sources")
        if self.kind != "object" and self.fields:
            raise ValueError("fields belong only to object sources")
        if self.kind in {"literal", "object"} and self.path:
            raise ValueError("literal/object sources cannot have paths")
        return self


class EventEmission(ContractModel):
    event: EventRef
    payload: ExecutionValue
