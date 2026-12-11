"""Typed authored foundation types contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, TypeAlias

from dryv.author.contracts.foundation.common import REF_KEY, CanonicalScalar, DeclRef, LengthState


@dataclass(frozen=True, slots=True)
class PrimitiveTypeState:
    name: Literal["string", "number", "boolean"]
    kind: Literal["primitive"] = "primitive"


@dataclass(frozen=True, slots=True)
class ReferenceTypeState:
    ref: DeclRef = field(metadata=REF_KEY)
    kind: Literal["reference"] = "reference"


@dataclass(frozen=True, slots=True)
class LiteralTypeState:
    value: CanonicalScalar | None
    kind: Literal["literal"] = "literal"


@dataclass(frozen=True, slots=True)
class ArrayTypeState:
    items: TypeExpressionState
    length: LengthState | None = None
    kind: Literal["array"] = "array"


@dataclass(frozen=True, slots=True)
class TupleTypeState:
    items: tuple[TypeExpressionState, ...]
    kind: Literal["tuple"] = "tuple"


@dataclass(frozen=True, slots=True)
class RecordTypeState:
    keys: TypeExpressionState
    values: TypeExpressionState
    kind: Literal["record"] = "record"


@dataclass(frozen=True, slots=True)
class ObjectTypeState:
    fields: dict[str, TypeExpressionState]
    required: tuple[str, ...]
    kind: Literal["object"] = "object"


@dataclass(frozen=True, slots=True)
class UnionTypeState:
    members: tuple[TypeExpressionState, ...]
    kind: Literal["union"] = "union"


@dataclass(frozen=True, slots=True)
class ParameterTypeState:
    name: str
    kind: Literal["parameter"] = "parameter"


@dataclass(frozen=True, slots=True)
class GenericTypeState:
    ref: DeclRef = field(metadata=REF_KEY)
    arguments: tuple[TypeExpressionState, ...] = ()
    kind: Literal["generic"] = "generic"


@dataclass(frozen=True, slots=True)
class NullableTypeState:
    value: TypeExpressionState
    kind: Literal["nullable"] = "nullable"


TypeExpressionState: TypeAlias = (
    PrimitiveTypeState
    | ReferenceTypeState
    | LiteralTypeState
    | ArrayTypeState
    | TupleTypeState
    | RecordTypeState
    | ObjectTypeState
    | UnionTypeState
    | ParameterTypeState
    | GenericTypeState
    | NullableTypeState
)


@dataclass(frozen=True, slots=True, kw_only=True)
class TypeParameterState:
    name: str
    description: str | None = None
