from __future__ import annotations

from typing import ClassVar, Literal, TypeAlias

from pydantic import ConfigDict, Field, RootModel, model_validator

from dryv.engine.contracts.semantic.foundation.common import (
    CanonicalValue,
    ContractModel,
    RoledMetadata,
)
from dryv.engine.contracts.semantic.foundation.refs import ExpressionRef, FeatureRef, GroupRef

from .constraints import TemporalDuration

ComparisonOperator: TypeAlias = Literal[
    "equal",
    "not-equal",
    "less-than",
    "less-than-or-equal",
    "greater-than",
    "greater-than-or-equal",
]
ArithmeticOperator: TypeAlias = Literal["add", "subtract", "multiply", "divide"]
LogicalOperator: TypeAlias = Literal["and", "or"]
UnaryOperator: TypeAlias = Literal["not"]
TemporalFunction: TypeAlias = Literal[
    "now",
    "in-time-zone",
    "date",
    "time",
    "date-time",
    "instant",
    "year-month",
]


class LiteralExpression(ContractModel):
    value: CanonicalValue


class ContextExpression(ContractModel):
    context: str = Field(min_length=1)
    path: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_path(self) -> ContextExpression:
        if any(not segment for segment in self.path):
            raise ValueError("expression context path segments must not be empty")
        return self


class DurationExpression(ContractModel):
    duration: TemporalDuration


class ComparisonExpression(ContractModel):
    operator: ComparisonOperator
    left: ExpressionValue
    right: ExpressionValue


class ArithmeticExpression(ContractModel):
    operator: ArithmeticOperator
    values: list[ExpressionValue] = Field(min_length=2)


class LogicalExpression(ContractModel):
    operator: LogicalOperator
    values: list[ExpressionValue] = Field(min_length=2)


class UnaryExpression(ContractModel):
    operator: UnaryOperator
    value: ExpressionValue


class NowExpression(ContractModel):
    function: Literal["now"]


class InTimeZoneExpression(ContractModel):
    function: Literal["in-time-zone"]
    value: ExpressionValue
    time_zone: str = Field(min_length=1)


class DateExpression(ContractModel):
    function: Literal["date"]
    value: ExpressionValue


class TimeExpression(ContractModel):
    function: Literal["time"]
    value: ExpressionValue


class DateTimeExpression(ContractModel):
    function: Literal["date-time"]
    value: ExpressionValue


class InstantExpression(ContractModel):
    function: Literal["instant"]
    value: ExpressionValue


class YearMonthExpression(ContractModel):
    function: Literal["year-month"]
    value: ExpressionValue


SpatialFunction: TypeAlias = Literal["envelope", "centroid", "area"]
TextFunction: TypeAlias = Literal["contains", "starts-with", "ends-with"]
UnknownOutcome: TypeAlias = Literal["false", "true"]


class NullExpression(ContractModel):
    """True when the value is null. Never unknown: a null operand is a definite answer."""

    function: Literal["is-null"]
    value: ExpressionValue


class EmptyExpression(ContractModel):
    """True when a text is empty or a collection has no member. A null value is unknown."""

    function: Literal["is-empty"]
    value: ExpressionValue


class ExistsExpression(ContractModel):
    """True when the related record or collection member the value names is present."""

    function: Literal["exists"]
    value: ExpressionValue


class TextExpression(ContractModel):
    """Match a text against another text, case-sensitively. A null value or operand is unknown."""

    function: TextFunction
    value: ExpressionValue
    operand: ExpressionValue


class SpatialExpression(ContractModel):
    function: SpatialFunction
    field: str = Field(min_length=1)


ExpressionNode: TypeAlias = (
    LiteralExpression
    | ContextExpression
    | DurationExpression
    | ComparisonExpression
    | ArithmeticExpression
    | LogicalExpression
    | UnaryExpression
    | NowExpression
    | InTimeZoneExpression
    | DateExpression
    | TimeExpression
    | DateTimeExpression
    | InstantExpression
    | YearMonthExpression
    | SpatialExpression
    | NullExpression
    | EmptyExpression
    | ExistsExpression
    | TextExpression
    | ExpressionRef
)


class ExpressionValue(RootModel[ExpressionNode]):
    """One recursively evaluable canonical expression value."""

    model_config = ConfigDict(frozen=True, strict=True)


class Expression(RoledMetadata):
    """A named, owned, reusable evaluable expression declaration.

    Like other feature-ownable declarations it names its owning Group and optional Feature.
    ``value`` holds the recursive expression tree that consumers evaluate.
    """

    role_words: ClassVar[frozenset[str]] = frozenset({"rule", "default", "check", "calculation"})

    group: GroupRef
    feature: FeatureRef | None = None
    description: str | None = None
    value: ExpressionValue
    # What a condition that evaluates to unknown (a comparison with a null operand) means where
    # this expression decides something. Omission means false: the record or request is not matched.
    unknown: UnknownOutcome | None = None


ExpressionValue.model_rebuild()
for _model in (
    ComparisonExpression,
    ArithmeticExpression,
    LogicalExpression,
    UnaryExpression,
    InTimeZoneExpression,
    DateExpression,
    TimeExpression,
    DateTimeExpression,
    InstantExpression,
    YearMonthExpression,
    NullExpression,
    EmptyExpression,
    ExistsExpression,
    TextExpression,
):
    _model.model_rebuild()
