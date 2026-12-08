from __future__ import annotations

from typing import ClassVar, TypeAlias

from pydantic import Field, field_validator

from dryv.engine.contracts.semantic.common import ContractModel, Scalar

UsageValue: TypeAlias = Scalar | list[Scalar]


class UsageReference(ContractModel):
    expected_prefix: ClassVar[str | None] = None
    ref: str = Field(validation_alias="$ref", serialization_alias="$ref", min_length=3)

    @field_validator("ref")
    @classmethod
    def validate_ref(cls, value: str) -> str:
        if not value.startswith("#/"):
            raise ValueError("usage references must be internal JSON Pointers starting with '#/'")
        if cls.expected_prefix is not None and not value.startswith(cls.expected_prefix):
            raise ValueError(f"reference must target {cls.expected_prefix}")
        suffix = value.removeprefix(cls.expected_prefix) if cls.expected_prefix else value[2:]
        if not suffix or "/" in suffix:
            raise ValueError("usage reference must target exactly one named entry")
        return value


class AuthoringSourceRef(UsageReference):
    expected_prefix = "#/sources/authoring/"

    @property
    def name(self) -> str:
        return self.ref.removeprefix("#/sources/authoring/")
