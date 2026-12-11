from __future__ import annotations

from typing import Literal, TypeAlias

from pydantic import Field, field_validator

from dryv.engine.contracts.semantic.definitions.types import TypeExpression

from .common import CanonicalValue, ContractModel

Presence: TypeAlias = Literal["inherit", "required", "optional"]


class Duration(ContractModel):
    seconds: int = Field(gt=0)


class ValueUsage(ContractModel):
    """Local usage meaning layered on a canonical type or definition."""

    type: TypeExpression
    presence: Presence = "required"
    default: CanonicalValue | None = None

    @field_validator("default", mode="before")
    @classmethod
    def validate_default(cls, value: object) -> CanonicalValue:
        if isinstance(value, CanonicalValue):
            return value
        return CanonicalValue.model_validate(value)
