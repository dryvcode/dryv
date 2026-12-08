from __future__ import annotations

from typing import Literal, TypeAlias

from pydantic import ConfigDict, Field, RootModel, field_validator, model_validator

from dryv.engine.contracts.semantic.foundation.common import ContractModel
from dryv.engine.contracts.semantic.foundation.refs import ExpressionRef


class LengthConstraint(ContractModel):
    """Canonical length constraint using either exact length or a bounded range."""

    exact: int | None = Field(default=None, ge=0)
    min: int | None = Field(default=None, ge=0)
    max: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_shape(self) -> LengthConstraint:
        if self.exact is not None:
            if self.min is not None or self.max is not None:
                raise ValueError("length exact cannot be combined with min or max")
            return self
        if self.min is None and self.max is None:
            raise ValueError("length requires exact or at least one of min/max")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("length min must not exceed max")
        return self


class RangeConstraint(ContractModel):
    """Inclusive canonical numeric range."""

    min: int | float | None = None
    max: int | float | None = None

    @model_validator(mode="after")
    def validate_shape(self) -> RangeConstraint:
        if self.min is None and self.max is None:
            raise ValueError("range requires at least one of min/max")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("range min must not exceed max")
        return self


class PatternConstraint(ContractModel):
    """Generic string matching constraints with explicit matching semantics."""

    match: list[str] | None = None
    starts: list[str] | None = None
    ends: list[str] | None = None
    allow: list[str] | None = None
    deny: list[str] | None = None

    @field_validator("match", "starts", "ends", "allow", "deny")
    @classmethod
    def validate_entries(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("pattern lists must not be empty")
        if any(item == "" for item in value):
            raise ValueError("pattern entries must not be empty")
        if len(set(value)) != len(value):
            raise ValueError("pattern entries must be unique")
        return sorted(value)

    @model_validator(mode="after")
    def validate_shape(self) -> PatternConstraint:
        if all(
            value is None for value in (self.match, self.starts, self.ends, self.allow, self.deny)
        ):
            raise ValueError("pattern requires at least one matching constraint")
        return self


class TemporalDuration(ContractModel):
    """Portable duration used by temporal constraints and expressions."""

    years: int | None = Field(default=None, ge=0)
    months: int | None = Field(default=None, ge=0)
    days: int | None = Field(default=None, ge=0)
    hours: int | None = Field(default=None, ge=0)
    minutes: int | None = Field(default=None, ge=0)
    seconds: int | None = Field(default=None, ge=0)
    milliseconds: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_shape(self) -> TemporalDuration:
        values = (
            self.years,
            self.months,
            self.days,
            self.hours,
            self.minutes,
            self.seconds,
            self.milliseconds,
        )
        if not any(value is not None and value > 0 for value in values):
            raise ValueError("temporal duration requires at least one positive unit")
        return self


class TemporalValue(RootModel[str | ExpressionRef]):
    """Canonical temporal bound: normalized absolute value or named expression reference."""

    model_config = ConfigDict(frozen=True, strict=True)


TemporalDirectionRule: TypeAlias = Literal[True] | TemporalDuration


class TemporalRange(ContractModel):
    min: TemporalValue | None = None
    max: TemporalValue | None = None

    @model_validator(mode="after")
    def validate_shape(self) -> TemporalRange:
        if self.min is None and self.max is None:
            raise ValueError("temporal range requires at least one of min/max")
        return self


class TemporalConstraint(ContractModel):
    """Canonical temporal rules with normalized absolute values and timezone context."""

    range: TemporalRange | None = None
    past: TemporalDirectionRule | None = None
    future: TemporalDirectionRule | None = None
    time_zone: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def validate_shape(self) -> TemporalConstraint:
        if self.range is None and self.past is None and self.future is None:
            raise ValueError("temporal requires range, past, or future")
        if self.past is not None and self.future is not None:
            raise ValueError("temporal cannot require both past and future")
        return self
