from __future__ import annotations

from typing import ClassVar, Literal, TypeAlias

from pydantic import Field, field_validator, model_validator

from .common import ContractModel


class Reference(ContractModel):
    """Typed internal JSON Pointer reference."""

    expected_prefix: ClassVar[str | None] = None
    ref: str = Field(validation_alias="$ref", serialization_alias="$ref", min_length=3)

    @field_validator("ref")
    @classmethod
    def validate_ref(cls, value: str) -> str:
        if not value.startswith("#/"):
            raise ValueError("Dryv references must be internal JSON Pointers starting with '#/'")
        if cls.expected_prefix is not None and not value.startswith(cls.expected_prefix):
            raise ValueError(f"reference must target {cls.expected_prefix}")
        return value


class GroupRef(Reference):
    expected_prefix = "#/groups/"


class QueryRef(Reference):
    expected_prefix = "#/queries/"


class PrimitivePropertyRef(Reference):
    expected_prefix = "#/properties/primitives/"


class EnumPropertyRef(Reference):
    expected_prefix = "#/properties/enums/"


class CompositePropertyRef(Reference):
    expected_prefix = "#/properties/composites/"


class LiteralPropertyRef(Reference):
    expected_prefix = "#/properties/literals/"


class UnionPropertyRef(Reference):
    expected_prefix = "#/properties/unions/"


class RecordPropertyRef(Reference):
    expected_prefix = "#/properties/records/"


class TuplePropertyRef(Reference):
    expected_prefix = "#/properties/tuples/"


class GenericPropertyRef(Reference):
    expected_prefix = "#/properties/generics/"


class TemporalPropertyRef(Reference):
    expected_prefix = "#/properties/temporal/"


class SchemaRef(Reference):
    expected_prefix = "#/schemas/"


class SchemaFieldRef(ContractModel):
    """Reference to a field on the effective meaning of one Schema."""

    ref: str = Field(validation_alias="$ref", serialization_alias="$ref", min_length=3)
    field: str = Field(min_length=1)

    @field_validator("ref")
    @classmethod
    def validate_ref(cls, value: str) -> str:
        if not value.startswith("#/schemas/"):
            raise ValueError("schema field reference must target #/schemas/")
        identity = value.removeprefix("#/schemas/")
        if not identity or "/" in identity:
            raise ValueError(
                "schema field reference must target a Schema identity, not a physical field path"
            )
        return value


class ExpressionRef(Reference):
    expected_prefix = "#/expressions/"


class PolicyRef(Reference):
    expected_prefix = "#/policies/"


class FailureRef(Reference):
    expected_prefix = "#/failures/"


class EventRef(Reference):
    expected_prefix = "#/events/"


class OperationRef(Reference):
    expected_prefix = "#/operations/"


class OperationPortRef(ContractModel):
    """Reference to an Operation's output or input, down to a nested schema field."""

    ref: str = Field(validation_alias="$ref", serialization_alias="$ref", min_length=3)
    direction: Literal["input", "output"]
    # An input field's name. Omitted: the output, or the whole input when it is a schema.
    field: str | None = Field(default=None, min_length=1)
    # Schema field names below that value. Through a list, it names that field of every item.
    path: list[str] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def validate_field(self) -> OperationPortRef:
        if self.path is not None and any(not segment for segment in self.path):
            raise ValueError("operation port path segments must not be empty")
        if self.direction == "output" and self.field is not None:
            raise ValueError("operation output references must not name a field")
        return self

    @field_validator("ref")
    @classmethod
    def validate_ref(cls, value: str) -> str:
        if not value.startswith("#/operations/"):
            raise ValueError("operation port reference must target #/operations/")
        identity = value.removeprefix("#/operations/")
        if not identity or "/" in identity:
            raise ValueError(
                "operation port reference must target an Operation identity, not a physical port path"
            )
        return value


class ViewRef(Reference):
    expected_prefix = "#/views/"


class ViewContextRef(ContractModel):
    """Reference to one named context value owned by a View."""

    ref: str = Field(validation_alias="$ref", serialization_alias="$ref", min_length=3)
    context: str = Field(min_length=1)

    @field_validator("ref")
    @classmethod
    def validate_ref(cls, value: str) -> str:
        if not value.startswith("#/views/"):
            raise ValueError("view context reference must target #/views/")
        identity = value.removeprefix("#/views/")
        if not identity or "/" in identity:
            raise ValueError(
                "view context reference must target a View identity, not a physical context path"
            )
        return value


class ViewPartRef(ContractModel):
    """Reference to one named Part owned by a View (decision 0012)."""

    ref: str = Field(validation_alias="$ref", serialization_alias="$ref", min_length=3)
    part: str = Field(min_length=1)

    @field_validator("ref")
    @classmethod
    def validate_ref(cls, value: str) -> str:
        if not value.startswith("#/views/"):
            raise ValueError("view part reference must target #/views/")
        return value


class WorkflowRef(Reference):
    expected_prefix = "#/workflows/"


class WorkflowPortRef(ContractModel):
    """Reference to one ordered input or output port of a Workflow."""

    ref: str = Field(validation_alias="$ref", serialization_alias="$ref", min_length=3)
    direction: Literal["input", "output"]
    index: int = Field(ge=0)

    @field_validator("ref")
    @classmethod
    def validate_ref(cls, value: str) -> str:
        if not value.startswith("#/workflows/"):
            raise ValueError("workflow port reference must target #/workflows/")
        identity = value.removeprefix("#/workflows/")
        if not identity or "/" in identity:
            raise ValueError(
                "workflow port reference must target a Workflow identity, not a physical port path"
            )
        return value


class WorkflowStepRef(ContractModel):
    """Reference to one named step owned by a Workflow."""

    ref: str = Field(validation_alias="$ref", serialization_alias="$ref", min_length=3)
    step: str = Field(min_length=1)

    @field_validator("ref")
    @classmethod
    def validate_ref(cls, value: str) -> str:
        if not value.startswith("#/workflows/"):
            raise ValueError("workflow step reference must target #/workflows/")
        identity = value.removeprefix("#/workflows/")
        if not identity or "/" in identity:
            raise ValueError(
                "workflow step reference must target a Workflow identity, not a physical step path"
            )
        return value


class SurfaceRef(Reference):
    expected_prefix = "#/surfaces/"


class ThemeRef(Reference):
    expected_prefix = "#/themes/"


class FeatureRef(Reference):
    expected_prefix = "#/features/"


class ApplicationRef(Reference):
    expected_prefix = "#/applications/"


PropertyRef: TypeAlias = (
    PrimitivePropertyRef
    | EnumPropertyRef
    | CompositePropertyRef
    | LiteralPropertyRef
    | UnionPropertyRef
    | RecordPropertyRef
    | TuplePropertyRef
    | GenericPropertyRef
    | TemporalPropertyRef
)
ValueRef: TypeAlias = PropertyRef | SchemaRef


class StoreRef(Reference):
    expected_prefix = "#/stores/"
