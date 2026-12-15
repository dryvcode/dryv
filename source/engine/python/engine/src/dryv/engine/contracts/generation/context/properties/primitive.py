from __future__ import annotations

from typing import Literal, TypeAlias

from pydantic import Field

from dryv.engine.contracts.generation.context.classification import PrimitiveClassificationContext
from dryv.engine.contracts.generation.context.common import ContextModel, SemanticLinkContext
from dryv.engine.contracts.generation.context.constraints import (
    LengthContext,
    PatternContext,
    RangeContext,
)
from dryv.engine.contracts.generation.context.properties.base import PropertyContextBase
from dryv.engine.contracts.semantic.common import CanonicalValue

PrimitiveKind: TypeAlias = Literal[
    "text",
    "format",
    "number",
    "integer",
    "decimal",
    "float",
    "double",
]


class PrimitiveConstraintsContext(ContextModel):
    length: LengthContext | None
    pattern: PatternContext | None
    range: RangeContext | None
    multiple_of: int | float | None
    bits: int | None
    unsigned: bool | None
    precision: int | None
    scale: int | None
    has_multiple_of: bool = False
    has_bits: bool = False
    has_unsigned: bool = False
    has_precision: bool = False
    has_scale: bool = False


class MoneyContext(ContextModel):
    currency: str | None
    minor_units: bool


class StringNormalizationContext(ContextModel):
    trim: Literal[True]


class PrimitivePropertyContext(PropertyContextBase):
    examples: list[CanonicalValue]
    is_: PrimitiveClassificationContext = Field(
        default_factory=PrimitiveClassificationContext,
        validation_alias="is",
        serialization_alias="is",
    )
    type: Literal["string", "number", "boolean", "file", "json"]
    media_types: list[str]
    max_bytes: int | None
    document: SemanticLinkContext | None
    kind: PrimitiveKind | None
    format: str | None
    money: MoneyContext | None
    normalization: StringNormalizationContext | None = None
    constraints: PrimitiveConstraintsContext
