from __future__ import annotations

import re
from typing import Annotated, ClassVar, Literal, TypeAlias

from pydantic import Field, field_validator, model_validator

from dryv.engine.contracts.semantic.foundation.common import (
    CanonicalValue,
    ContractModel,
    LiteralValue,
    RoledMetadata,
    Scalar,
)
from dryv.engine.contracts.semantic.foundation.refs import (
    ExpressionRef,
    FeatureRef,
    GroupRef,
    PropertyRef,
    SchemaRef,
    TemporalPropertyRef,
)
from dryv.engine.contracts.semantic.foundation.roles import PROPERTY_ROLES

from .constraints import (
    LengthConstraint,
    PatternConstraint,
    RangeConstraint,
    TemporalDirectionRule,
    TemporalRange,
)
from .schemas import CompositeField
from .types import TypeExpression, TypeParameterDefinition

StringKind: TypeAlias = Literal["text", "format"]
StringFormat: TypeAlias = Literal[
    "uuid",
    "ulid",
    "email",
    "url",
    "uri",
    "hostname",
    "ip",
    "ipv4",
    "ipv6",
    "phone",
    "e164",
    "slug",
    "hex-color",
    "base64",
    "hex",
    "jwt",
    "semver",
    "mime-type",
    "locale",
    "language-tag",
    "country-code",
    "currency-code",
    "path",
    "file-path",
    "file-name",
    "regex",
    "html",
    "markdown",
    "json",
    "yaml",
    "xml",
    "csv",
]
NumberKind: TypeAlias = Literal["number", "integer", "decimal", "float", "double"]
TemporalKind: TypeAlias = Literal[
    "date",
    "time",
    "date-time",
    "instant",
    "zoned-date-time",
    "duration",
    "interval",
    "year-month",
    "month-day",
]
TemporalPrecision: TypeAlias = Literal["second", "millisecond", "microsecond"]

_OPAQUE_STRING_FORMATS = frozenset({"uuid", "ulid", "base64", "hex", "jwt"})


class PropertyDeprecation(ContractModel):
    since: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    replaced_by: PropertyRef | None = None


class PropertyDefinitionBase(RoledMetadata):
    role_words: ClassVar[frozenset[str]] = PROPERTY_ROLES
    group: GroupRef
    feature: FeatureRef | None = None
    description: str | None = None
    examples: list[CanonicalValue] = Field(default_factory=list)
    deprecated: PropertyDeprecation | None = None
    removed: bool = False

    @model_validator(mode="after")
    def validate_lifecycle(self) -> PropertyDefinitionBase:
        if self.removed and self.deprecated is None:
            raise ValueError("removed properties must include deprecated metadata")
        return self


class StringNormalization(ContractModel):
    """Unicode White_Space trimming before constraints, when implemented by a consumer."""

    trim: Literal[True]

    @field_validator("trim", mode="before")
    @classmethod
    def validate_trim(cls, value: object) -> Literal[True]:
        if value is not True:
            raise ValueError("normalization trim must be the boolean true")
        return True


class StringProperty(PropertyDefinitionBase):
    type: Literal["string"] = "string"
    kind: StringKind
    format: StringFormat | None = None
    length: LengthConstraint | None = None
    pattern: PatternConstraint | None = None
    normalization: StringNormalization | None = None

    @model_validator(mode="after")
    def validate_string_shape(self) -> StringProperty:
        if self.kind == "text":
            if self.format is not None:
                raise ValueError("text string properties must not define format")
            return self
        if self.normalization is not None:
            raise ValueError("normalization requires a text string property")
        if self.format is None:
            raise ValueError("format string properties require format")
        if self.format in _OPAQUE_STRING_FORMATS and (
            self.length is not None or self.pattern is not None
        ):
            raise ValueError(
                f"opaque string format {self.format!r} must not define length or pattern"
            )
        return self


class NumberProperty(PropertyDefinitionBase):
    type: Literal["number"] = "number"
    kind: NumberKind
    format: str | None = Field(default=None, min_length=1)
    range: RangeConstraint | None = None
    multiple_of: int | float | None = Field(default=None, gt=0)
    bits: int | None = Field(default=None, gt=0)
    unsigned: bool | None = None
    precision: int | None = Field(default=None, gt=0)
    scale: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    """ISO 4217 code of a money amount."""
    minor_units: Literal[True] | None = None
    """The amount counts minor units (cents), so it is an integer."""

    @model_validator(mode="after")
    def validate_number_shape(self) -> NumberProperty:
        if (self.currency is not None or self.minor_units) and self.format != "money":
            raise ValueError("currency and minor_units are only valid for money properties")
        if self.format == "money":
            if self.minor_units and self.kind != "integer":
                raise ValueError("money in minor units must be an integer")
            if not self.minor_units and self.kind != "decimal":
                raise ValueError("money in major units must be a decimal")
        if self.kind == "integer":
            if self.precision is not None or self.scale is not None:
                raise ValueError("integer number properties must not define precision or scale")
        else:
            if self.bits is not None or self.unsigned is not None:
                raise ValueError("bits and unsigned are only valid for integer number properties")

        if self.kind == "decimal":
            if self.precision is None or self.scale is None:
                raise ValueError("decimal number properties require precision and scale")
            if self.scale > self.precision:
                raise ValueError("decimal scale must not exceed precision")
        elif self.precision is not None or self.scale is not None:
            raise ValueError("precision and scale are only valid for decimal number properties")
        return self


class BooleanProperty(PropertyDefinitionBase):
    type: Literal["boolean"] = "boolean"


class FileProperty(PropertyDefinitionBase):
    """What makes a file valid. Where its bytes are kept is not a property."""

    type: Literal["file"] = "file"
    media_types: list[str] = Field(min_length=1)
    max_bytes: int | None = Field(default=None, gt=0)

    @field_validator("media_types")
    @classmethod
    def validate_media_types(cls, values: list[str]) -> list[str]:
        if any(not re.fullmatch(r"[a-z0-9.+-]+/(\*|[a-z0-9.+-]+)", value) for value in values):
            raise ValueError("media types are written type/subtype or type/*")
        return values


class JsonProperty(PropertyDefinitionBase):
    """A value that is a JSON document, optionally of a declared schema."""

    type: Literal["json"] = "json"
    document: SchemaRef | None = None


PrimitiveProperty: TypeAlias = Annotated[
    StringProperty | NumberProperty | BooleanProperty | FileProperty | JsonProperty,
    Field(discriminator="type"),
]


class TemporalProperty(PropertyDefinitionBase):
    kind: TemporalKind
    precision: TemporalPrecision | None = None
    point: TemporalPropertyRef | None = None
    range: TemporalRange | None = None
    past: TemporalDirectionRule | None = None
    future: TemporalDirectionRule | None = None
    time_zone: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def validate_temporal_shape(self) -> TemporalProperty:
        if self.kind in {"instant", "zoned-date-time"}:
            if self.precision is None:
                raise ValueError(f"{self.kind} temporal properties require precision")
        elif self.precision is not None:
            raise ValueError(f"precision is not valid for temporal kind {self.kind!r}")

        if self.kind == "interval":
            if self.point is None:
                raise ValueError("interval temporal properties require point")
        elif self.point is not None:
            raise ValueError("point is only valid for interval temporal properties")

        if self.past is not None and self.future is not None:
            raise ValueError("temporal properties cannot require both past and future")
        return self


class EnumMember(ContractModel):
    value: Scalar
    title: str | None = None
    description: str | None = None


class EnumProperty(PropertyDefinitionBase):
    values: dict[str, EnumMember] = Field(min_length=1)
    ordered: bool = False

    @field_validator("values")
    @classmethod
    def validate_member_keys(cls, values: dict[str, EnumMember]) -> dict[str, EnumMember]:
        for key in values:
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
                raise ValueError(f"invalid enum member key {key!r}: expected an identifier")
        return values


class CompositeProperty(PropertyDefinitionBase):
    fields: dict[str, CompositeField] = Field(default_factory=dict)
    invariants: list[ExpressionRef] = Field(default_factory=list)

    @property
    def root(self) -> dict[str, CompositeField]:
        return self.fields


class LiteralProperty(PropertyDefinitionBase):
    value: LiteralValue


class UnionProperty(PropertyDefinitionBase):
    representation: Literal["adjacent", "internal"] | None = None
    discriminant: str = Field(min_length=1)
    members: dict[str, TypeExpression] = Field(min_length=2)

    @field_validator("members")
    @classmethod
    def validate_member_keys(cls, value: dict[str, TypeExpression]) -> dict[str, TypeExpression]:
        if any(not name for name in value):
            raise ValueError("union member names must not be empty")
        return value


class RecordProperty(PropertyDefinitionBase):
    keys: TypeExpression
    values: TypeExpression


class TupleProperty(PropertyDefinitionBase):
    items: list[TypeExpression] = Field(min_length=1)


class GenericDefinitionProperty(PropertyDefinitionBase):
    kind: Literal["definition"] = "definition"
    parameters: list[TypeParameterDefinition] = Field(min_length=1)
    value: TypeExpression

    @model_validator(mode="after")
    def validate_parameters(self) -> GenericDefinitionProperty:
        names = [parameter.name for parameter in self.parameters]
        if len(set(names)) != len(names):
            raise ValueError("generic property parameters must have unique names")
        return self


class GenericApplicationProperty(PropertyDefinitionBase):
    kind: Literal["application"] = "application"
    target: str = Field(validation_alias="$ref", serialization_alias="$ref", min_length=3)
    arguments: list[TypeExpression] = Field(min_length=1)

    @field_validator("target")
    @classmethod
    def validate_target(cls, value: str) -> str:
        if not value.startswith("#/properties/generics/"):
            raise ValueError("generic applications must target #/properties/generics/")
        return value


GenericProperty: TypeAlias = Annotated[
    GenericDefinitionProperty | GenericApplicationProperty,
    Field(discriminator="kind"),
]

PropertyDefinition: TypeAlias = (
    PrimitiveProperty
    | EnumProperty
    | CompositeProperty
    | LiteralProperty
    | UnionProperty
    | RecordProperty
    | TupleProperty
    | GenericDefinitionProperty
    | GenericApplicationProperty
    | TemporalProperty
)


class Properties(ContractModel):
    primitives: dict[str, PrimitiveProperty] = Field(default_factory=dict)
    enums: dict[str, EnumProperty] = Field(default_factory=dict)
    composites: dict[str, CompositeProperty] = Field(default_factory=dict)
    literals: dict[str, LiteralProperty] = Field(default_factory=dict)
    unions: dict[str, UnionProperty] = Field(default_factory=dict)
    records: dict[str, RecordProperty] = Field(default_factory=dict)
    tuples: dict[str, TupleProperty] = Field(default_factory=dict)
    generics: dict[str, GenericProperty] = Field(default_factory=dict)
    temporal: dict[str, TemporalProperty] = Field(default_factory=dict)
