from __future__ import annotations

from pydantic import Field

from dryv.engine.contracts.generation.context.common import ContextModel, SemanticLinkContext


class LengthContext(ContextModel):
    exact: int | None
    min: int | None
    max: int | None
    has_exact: bool = False
    has_min: bool = False
    has_max: bool = False


class PatternContext(ContextModel):
    match: list[str]
    starts: list[str]
    ends: list[str]
    allow: list[str]
    deny: list[str]
    # Each list as JSON string literals, for renderers that cannot encode values.
    match_json: list[str] = Field(default_factory=list)
    starts_json: list[str] = Field(default_factory=list)
    ends_json: list[str] = Field(default_factory=list)
    allow_json: list[str] = Field(default_factory=list)
    deny_json: list[str] = Field(default_factory=list)


class RangeContext(ContextModel):
    min: int | float | None
    max: int | float | None
    has_min: bool = False
    has_max: bool = False


class ArrayBoundsContext(ContextModel):
    min: int | None
    max: int | None
    has_min: bool = False
    has_max: bool = False


class DurationContext(ContextModel):
    years: int | None
    months: int | None
    days: int | None
    hours: int | None
    minutes: int | None
    seconds: int | None
    milliseconds: int | None


class TemporalRangeContext(ContextModel):
    min: str | SemanticLinkContext | None
    max: str | SemanticLinkContext | None
