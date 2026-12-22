"""Typed authored behavior expression contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, TypeAlias

from dryv.author.contracts.foundation.common import (
    CanonicalValue,
    DeclRef,
    NoteState,
    TemporalDurationState,
)


@dataclass(frozen=True, slots=True)
class LiteralExpressionState:
    value: CanonicalValue


@dataclass(frozen=True, slots=True)
class ContextExpressionState:
    context: str
    path: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True)
class DurationExpressionState:
    duration: TemporalDurationState


@dataclass(frozen=True, slots=True)
class ComparisonExpressionState:
    operator: str
    left: ExpressionNodeState
    right: ExpressionNodeState


@dataclass(frozen=True, slots=True)
class ArithmeticExpressionState:
    operator: str
    values: tuple[ExpressionNodeState, ...]


@dataclass(frozen=True, slots=True)
class LogicalExpressionState:
    operator: str
    values: tuple[ExpressionNodeState, ...]


@dataclass(frozen=True, slots=True)
class UnaryExpressionState:
    operator: str
    value: ExpressionNodeState


@dataclass(frozen=True, slots=True)
class NowExpressionState:
    function: Literal["now"] = "now"


@dataclass(frozen=True, slots=True)
class InTimeZoneExpressionState:
    value: ExpressionNodeState
    time_zone: str
    function: Literal["in-time-zone"] = "in-time-zone"


@dataclass(frozen=True, slots=True)
class ConvertExpressionState:
    function: Literal["date", "time", "date-time", "instant", "year-month"]
    value: ExpressionNodeState


@dataclass(frozen=True, slots=True)
class ProbeExpressionState:
    """A null, empty or presence test of one value."""

    function: Literal["is-null", "is-empty", "exists"]
    value: ExpressionNodeState


@dataclass(frozen=True, slots=True)
class TextExpressionState:
    """A case-sensitive text match of a value against an operand."""

    function: Literal["contains", "starts-with", "ends-with"]
    value: ExpressionNodeState
    operand: ExpressionNodeState


SpatialFunction: TypeAlias = Literal["envelope", "centroid", "area"]


@dataclass(frozen=True, slots=True)
class SpatialExpressionState:
    function: SpatialFunction
    field: str


ExpressionNodeState: TypeAlias = (
    SpatialExpressionState
    | LiteralExpressionState
    | ContextExpressionState
    | DurationExpressionState
    | ComparisonExpressionState
    | ArithmeticExpressionState
    | LogicalExpressionState
    | UnaryExpressionState
    | NowExpressionState
    | InTimeZoneExpressionState
    | ConvertExpressionState
    | ProbeExpressionState
    | TextExpressionState
    | DeclRef
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ExpressionState:
    value: ExpressionNodeState
    group: DeclRef | None = None
    feature: DeclRef | None = None
    tags: tuple[str, ...] | None = None
    roles: tuple[str, ...] | None = None
    notes: tuple[NoteState, ...] | None = None
    description: str | None = None
    # What a condition that evaluates to unknown means where this expression decides something.
    unknown: Literal["false", "true"] | None = None
