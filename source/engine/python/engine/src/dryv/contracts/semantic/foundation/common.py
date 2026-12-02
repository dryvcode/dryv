from __future__ import annotations

from typing import Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field, RootModel, field_validator

Scalar: TypeAlias = str | int | float | bool
LiteralValue: TypeAlias = str | int | float | bool | None
ExplanationKind: TypeAlias = Literal[
    "info",
    "hint",
    "security",
    "usage",
    "implementation",
    "warning",
    "example",
]


class ContractModel(BaseModel):
    """Base model for canonical Dryv contracts."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        validate_by_name=True,
        validate_by_alias=True,
        strict=True,
    )


class Explanation(ContractModel):
    """Structured advisory context that never replaces canonical semantics."""

    kind: ExplanationKind
    text: str = Field(min_length=1)


class SemanticMetadata(ContractModel):
    """Universal optional metadata shared by first-class semantic declarations."""

    tags: list[str] | None = None
    explanations: list[Explanation] | None = None

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("tags must be omitted when empty")
        if any(not tag for tag in value):
            raise ValueError("tags must not contain empty values")
        if len(set(value)) != len(value):
            raise ValueError("tags must be unique")
        return sorted(value)

    @field_validator("explanations")
    @classmethod
    def validate_explanations(
        cls,
        value: list[Explanation] | None,
    ) -> list[Explanation] | None:
        if value is not None and not value:
            raise ValueError("explanations must be omitted when empty")
        return value


class CanonicalValue(RootModel[object]):
    """Recursive JSON-compatible value used by canonical literals/defaults."""

    model_config = ConfigDict(frozen=True, strict=True)

    @field_validator("root", mode="before")
    @classmethod
    def validate_root(cls, value: object) -> object:
        if value is None or isinstance(value, (str, bool, int, float)):
            return value
        if isinstance(value, list):
            return [
                item if isinstance(item, CanonicalValue) else CanonicalValue.model_validate(item)
                for item in value
            ]
        if isinstance(value, dict):
            if not all(isinstance(key, str) for key in value):
                raise TypeError("canonical object keys must be strings")
            return {
                key: item
                if isinstance(item, CanonicalValue)
                else CanonicalValue.model_validate(item)
                for key, item in value.items()
            }
        raise TypeError("canonical value must be JSON-compatible")


class Info(ContractModel):
    title: str = Field(min_length=1)
    version: str = Field(min_length=1)
    description: str | None = None
