from __future__ import annotations

from typing import Literal, TypeAlias

from pydantic import Field

from dryv.engine.contracts.generation.context.classification import TemporalClassificationContext
from dryv.engine.contracts.generation.context.common import ContextModel, SemanticLinkContext
from dryv.engine.contracts.generation.context.constraints import (
    DurationContext,
    TemporalRangeContext,
)
from dryv.engine.contracts.generation.context.properties.base import PropertyContextBase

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


class TemporalConstraintsContext(ContextModel):
    range: TemporalRangeContext | None
    past: bool | DurationContext | None
    future: bool | DurationContext | None
    time_zone: str | None


class TemporalPropertyContext(PropertyContextBase):
    is_: TemporalClassificationContext = Field(
        default_factory=TemporalClassificationContext,
        validation_alias="is",
        serialization_alias="is",
    )
    kind: TemporalKind
    precision: TemporalPrecision | None
    point: SemanticLinkContext | None
    constraints: TemporalConstraintsContext
