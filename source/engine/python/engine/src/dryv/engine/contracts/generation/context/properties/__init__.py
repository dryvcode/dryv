"""Renderer-facing reusable property context contracts."""

from typing import TypeAlias

from .base import PropertyContextBase
from .composite import CompositeFieldContext, CompositePropertyContext
from .enum import EnumPropertyContext, EnumValueContext
from .literal import LiteralPropertyContext, LiteralValueContext
from .primitive import (
    MoneyContext,
    PrimitiveConstraintsContext,
    PrimitivePropertyContext,
    StringNormalizationContext,
)
from .structural import (
    GenericParameterContext,
    GenericPropertyContext,
    RecordPropertyContext,
    TupleItemContext,
    TuplePropertyContext,
    UnionMemberContext,
    UnionPropertyContext,
)
from .temporal import TemporalConstraintsContext, TemporalPropertyContext

PropertyContext: TypeAlias = (
    PrimitivePropertyContext
    | EnumPropertyContext
    | CompositePropertyContext
    | LiteralPropertyContext
    | UnionPropertyContext
    | RecordPropertyContext
    | TuplePropertyContext
    | GenericPropertyContext
    | TemporalPropertyContext
)

__all__ = [
    "CompositeFieldContext",
    "CompositePropertyContext",
    "EnumPropertyContext",
    "EnumValueContext",
    "GenericParameterContext",
    "GenericPropertyContext",
    "LiteralPropertyContext",
    "LiteralValueContext",
    "MoneyContext",
    "PrimitiveConstraintsContext",
    "PrimitivePropertyContext",
    "PropertyContext",
    "PropertyContextBase",
    "RecordPropertyContext",
    "StringNormalizationContext",
    "TemporalConstraintsContext",
    "TemporalPropertyContext",
    "TupleItemContext",
    "TuplePropertyContext",
    "UnionMemberContext",
    "UnionPropertyContext",
]
