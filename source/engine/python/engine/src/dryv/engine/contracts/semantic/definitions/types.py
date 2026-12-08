from __future__ import annotations

import json
from itertools import pairwise
from typing import Annotated, Literal, TypeAlias

from pydantic import ConfigDict, Field, RootModel, field_validator, model_validator

from dryv.engine.contracts.semantic.foundation.common import ContractModel, LiteralValue

from .constraints import LengthConstraint

PrimitiveType: TypeAlias = Literal["string", "number", "boolean"]

_PROPERTY_REFERENCE_PREFIXES = (
    "#/properties/primitives/",
    "#/properties/enums/",
    "#/properties/composites/",
    "#/properties/literals/",
    "#/properties/unions/",
    "#/properties/records/",
    "#/properties/tuples/",
    "#/properties/generics/",
    "#/properties/temporal/",
)


class PrimitiveTypeExpression(ContractModel):
    kind: Literal["primitive"] = "primitive"
    name: PrimitiveType


class ReferenceTypeExpression(ContractModel):
    kind: Literal["reference"] = "reference"
    ref: str = Field(validation_alias="$ref", serialization_alias="$ref", min_length=3)

    @field_validator("ref")
    @classmethod
    def validate_target(cls, value: str) -> str:
        if not value.startswith((*_PROPERTY_REFERENCE_PREFIXES, "#/schemas/")):
            raise ValueError("type reference must target a reusable property or schema")
        return value


class LiteralTypeExpression(ContractModel):
    kind: Literal["literal"] = "literal"
    value: LiteralValue


class ArrayTypeExpression(ContractModel):
    kind: Literal["array"] = "array"
    items: TypeExpression
    length: LengthConstraint | None = None


class TupleTypeExpression(ContractModel):
    kind: Literal["tuple"] = "tuple"
    items: list[TypeExpression] = Field(default_factory=list)


class RecordTypeExpression(ContractModel):
    kind: Literal["record"] = "record"
    keys: TypeExpression
    values: TypeExpression


class ObjectTypeExpression(ContractModel):
    kind: Literal["object"] = "object"
    fields: dict[str, TypeExpression] = Field(default_factory=dict)
    required: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_required(self) -> ObjectTypeExpression:
        if len(set(self.required)) != len(self.required):
            raise ValueError("object required fields must not contain duplicates")
        missing = sorted(set(self.required) - set(self.fields))
        if missing:
            raise ValueError(f"object required fields are not defined: {', '.join(missing)}")
        object.__setattr__(self, "required", sorted(self.required))
        return self


class UnionTypeExpression(ContractModel):
    kind: Literal["union"] = "union"
    members: list[TypeExpression] = Field(min_length=2)

    @model_validator(mode="after")
    def normalize_members(self) -> UnionTypeExpression:
        flattened: list[TypeExpression] = []
        for member in self.members:
            if isinstance(member.root, UnionTypeExpression):
                flattened.extend(member.root.members)
            else:
                flattened.append(member)
        flattened.sort(key=_expression_key)
        for previous, current in pairwise(flattened):
            if previous == current:
                raise ValueError("union members must be unique")
        if len(flattened) < 2:
            raise ValueError("union must contain at least two distinct members")
        object.__setattr__(self, "members", flattened)
        return self


class TypeParameterExpression(ContractModel):
    kind: Literal["parameter"] = "parameter"
    name: str = Field(min_length=1)


class GenericApplicationExpression(ContractModel):
    kind: Literal["generic"] = "generic"
    target: str = Field(validation_alias="$ref", serialization_alias="$ref", min_length=3)
    arguments: list[TypeExpression] = Field(default_factory=list)

    @field_validator("target")
    @classmethod
    def validate_target(cls, value: str) -> str:
        if not value.startswith("#/properties/generics/"):
            raise ValueError("generic applications must target #/properties/generics/")
        return value


class NullableTypeExpression(ContractModel):
    kind: Literal["nullable"] = "nullable"
    value: TypeExpression


class TypeExpression(
    RootModel[
        Annotated[
            PrimitiveTypeExpression
            | ReferenceTypeExpression
            | LiteralTypeExpression
            | ArrayTypeExpression
            | TupleTypeExpression
            | RecordTypeExpression
            | ObjectTypeExpression
            | UnionTypeExpression
            | TypeParameterExpression
            | GenericApplicationExpression
            | NullableTypeExpression,
            Field(discriminator="kind"),
        ]
    ]
):
    """Recursive canonical value expression used inside Runtime IR contracts.

    Intrinsic unknown/dynamic values are deliberately excluded. They are legal only
    as direct schema/composite field targets and never as recursive type members.
    """

    model_config = ConfigDict(frozen=True, strict=True)


TypeExpression.model_rebuild()
for _model in (
    ArrayTypeExpression,
    TupleTypeExpression,
    RecordTypeExpression,
    ObjectTypeExpression,
    UnionTypeExpression,
    GenericApplicationExpression,
    NullableTypeExpression,
):
    _model.model_rebuild()


def _expression_key(value: TypeExpression) -> str:
    return json.dumps(
        value.model_dump(by_alias=True, exclude_none=True),
        sort_keys=True,
        separators=(",", ":"),
    )


class TypeParameterDefinition(ContractModel):
    name: str = Field(min_length=1)
    description: str | None = None
