"""Typed authored foundation properties contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, TypeAlias

from dryv.author.contracts.foundation.common import (
    REF_KEY,
    CanonicalScalar,
    CanonicalValue,
    DeclRef,
    DeprecationState,
    LengthState,
    NoteState,
    PatternState,
    RangeState,
    StringFormat,
    TemporalDurationState,
)
from dryv.author.contracts.foundation.normalization import StringNormalizationState
from dryv.author.contracts.foundation.types import TypeExpressionState, TypeParameterState
from dryv.author.contracts.schema.fields import CompositeFieldState


@dataclass(frozen=True, slots=True, kw_only=True)
class PropertyBaseState:
    tags: tuple[str, ...] | None = None
    roles: tuple[str, ...] | None = None
    notes: tuple[NoteState, ...] | None = None
    group: DeclRef | None = None
    feature: DeclRef | None = None
    description: str | None = None
    examples: tuple[CanonicalValue, ...] = ()
    deprecated: DeprecationState | None = None
    removed: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class StringPropertyState(PropertyBaseState):
    kind: Literal["text", "format"]
    type: Literal["string"] = "string"
    format: StringFormat | None = None
    length: LengthState | None = None
    pattern: PatternState | None = None
    normalization: StringNormalizationState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class NumberPropertyState(PropertyBaseState):
    kind: Literal["number", "integer", "decimal", "float", "double"]
    type: Literal["number"] = "number"
    format: str | None = None
    range: RangeState | None = None
    multiple_of: int | float | None = None
    bits: int | None = None
    unsigned: bool | None = None
    precision: int | None = None
    scale: int | None = None
    currency: str | None = None
    minor_units: Literal[True] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class BooleanPropertyState(PropertyBaseState):
    type: Literal["boolean"] = "boolean"


@dataclass(frozen=True, slots=True, kw_only=True)
class FilePropertyState(PropertyBaseState):
    type: Literal["file"] = "file"
    media_types: tuple[str, ...]
    max_bytes: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class JsonPropertyState(PropertyBaseState):
    type: Literal["json"] = "json"
    document: DeclRef | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TemporalRangeState:
    min: str | DeclRef | None = None
    max: str | DeclRef | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TemporalPropertyState(PropertyBaseState):
    kind: str
    precision: Literal["second", "millisecond", "microsecond"] | None = None
    point: DeclRef | None = None
    range: TemporalRangeState | None = None
    past: Literal[True] | TemporalDurationState | None = None
    future: Literal[True] | TemporalDurationState | None = None
    time_zone: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class EnumMemberState:
    value: CanonicalScalar
    title: str | None = None
    description: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class EnumPropertyState(PropertyBaseState):
    values: dict[str, EnumMemberState]
    ordered: Literal[True] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class CompositePropertyState(PropertyBaseState):
    fields: dict[str, CompositeFieldState]
    invariants: tuple[DeclRef, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class LiteralPropertyState(PropertyBaseState):
    value: CanonicalScalar | None


@dataclass(frozen=True, slots=True, kw_only=True)
class UnionPropertyState(PropertyBaseState):
    representation: Literal["adjacent", "internal"] | None = None
    discriminant: str
    members: dict[str, TypeExpressionState]


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordPropertyState(PropertyBaseState):
    keys: TypeExpressionState
    values: TypeExpressionState


@dataclass(frozen=True, slots=True, kw_only=True)
class TuplePropertyState(PropertyBaseState):
    items: tuple[TypeExpressionState, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class GenericDefinitionState(PropertyBaseState):
    parameters: tuple[TypeParameterState, ...]
    value: TypeExpressionState
    kind: Literal["definition"] = "definition"


@dataclass(frozen=True, slots=True, kw_only=True)
class GenericApplicationState(PropertyBaseState):
    ref: DeclRef = field(metadata=REF_KEY)
    arguments: tuple[TypeExpressionState, ...]
    kind: Literal["application"] = "application"


PropertyState: TypeAlias = (
    StringPropertyState
    | NumberPropertyState
    | BooleanPropertyState
    | FilePropertyState
    | JsonPropertyState
    | TemporalPropertyState
    | EnumPropertyState
    | CompositePropertyState
    | LiteralPropertyState
    | UnionPropertyState
    | RecordPropertyState
    | TuplePropertyState
    | GenericDefinitionState
    | GenericApplicationState
)
