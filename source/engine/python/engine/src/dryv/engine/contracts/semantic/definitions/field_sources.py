from __future__ import annotations

from typing import Annotated, Literal, TypeAlias

from pydantic import Field, field_validator

from dryv.engine.contracts.semantic.foundation.common import ContractModel
from dryv.engine.contracts.semantic.foundation.refs import OperationPortRef, SchemaFieldRef

SourcePurpose: TypeAlias = Literal["value", "resolve", "options"]


class SourceValueInput(ContractModel):
    kind: Literal["value"] = "value"


class SourceFieldInput(ContractModel):
    kind: Literal["field"] = "field"
    value: SchemaFieldRef


FieldSourceInput: TypeAlias = Annotated[
    SourceValueInput | SourceFieldInput,
    Field(discriminator="kind"),
]


class FieldSourceBinding(ContractModel):
    target: OperationPortRef
    source: FieldSourceInput


class FieldSource(ContractModel):
    purpose: SourcePurpose
    output: OperationPortRef
    inputs: list[FieldSourceBinding] | None = None

    @field_validator("inputs")
    @classmethod
    def validate_inputs(
        cls, value: list[FieldSourceBinding] | None
    ) -> list[FieldSourceBinding] | None:
        if value is not None and not value:
            raise ValueError("source inputs must be omitted when empty")
        return value
