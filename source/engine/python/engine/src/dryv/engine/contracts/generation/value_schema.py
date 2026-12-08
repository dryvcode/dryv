from __future__ import annotations

from pydantic import Field, SerializerFunctionWrapHandler, model_serializer

from dryv.engine.contracts.semantic.foundation.common import CanonicalValue, ContractModel


class ValueSchema(ContractModel):
    type: str | None = None
    ref: str | None = Field(default=None, validation_alias="$ref", serialization_alias="$ref")
    definitions: dict[str, ValueSchema] | None = Field(
        default=None, validation_alias="$defs", serialization_alias="$defs"
    )
    properties: dict[str, ValueSchema] | None = None
    required: list[str] | None = None
    additional_properties: ValueSchema | bool | None = Field(
        default=None,
        validation_alias="additionalProperties",
        serialization_alias="additionalProperties",
    )
    items: ValueSchema | bool | None = None
    prefix_items: list[ValueSchema] | None = Field(
        default=None, validation_alias="prefixItems", serialization_alias="prefixItems"
    )
    min_items: int | None = Field(
        default=None, validation_alias="minItems", serialization_alias="minItems"
    )
    max_items: int | None = Field(
        default=None, validation_alias="maxItems", serialization_alias="maxItems"
    )
    any_of: list[ValueSchema] | None = Field(
        default=None, validation_alias="anyOf", serialization_alias="anyOf"
    )
    enum: list[CanonicalValue] | None = None
    minimum: float | None = None
    maximum: float | None = None
    min_length: int | None = Field(
        default=None, validation_alias="minLength", serialization_alias="minLength"
    )
    max_length: int | None = Field(
        default=None, validation_alias="maxLength", serialization_alias="maxLength"
    )
    pattern: str | None = None

    @model_serializer(mode="wrap")
    def omit_unset_schema_keywords(self, handler: SerializerFunctionWrapHandler) -> object:
        return {key: value for key, value in handler(self).items() if value is not None}
