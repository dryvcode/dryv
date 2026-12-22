from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Annotated, Literal, Self, TypeAlias

from pydantic import (
    AfterValidator,
    Field,
    SerializerFunctionWrapHandler,
    StringConstraints,
    field_validator,
    model_serializer,
    model_validator,
)

from dryv.engine.contracts.semantic.common import ContractModel

RegistryKey: TypeAlias = Annotated[
    str,
    StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9_-]*$"),
]
ContextKey: TypeAlias = Annotated[
    str,
    StringConstraints(pattern=r"^[a-z][a-z0-9_]*$"),
]

PackInputType: TypeAlias = Literal[
    "string",
    "number",
    "boolean",
    "string[]",
    "number[]",
    "boolean[]",
]
PackInputScalar: TypeAlias = str | int | float | bool
PackInputValue: TypeAlias = PackInputScalar | list[str] | list[int | float] | list[bool]

_EXTENSION_PATTERN = re.compile(r"^\.[A-Za-z0-9][A-Za-z0-9._-]*$")


def _validate_pack_source(value: str) -> str:
    if not value.strip():
        raise ValueError("pack source must not be empty")
    if "\\" in value:
        raise ValueError("pack source must use '/' as the portable separator")
    if value == ".":
        return value
    segments = value.split("/")
    if any(segment in {"", ".", ".."} for segment in segments):
        raise ValueError("pack source must not contain empty, '.' or '..' segments")
    if PurePosixPath(value).is_absolute():
        raise ValueError("pack source must be relative to the pack root")
    return value


PackSourceRoot: TypeAlias = Annotated[str, AfterValidator(_validate_pack_source)]


def _matches_input_type(value: PackInputValue, input_type: PackInputType) -> bool:
    if input_type == "string":
        return isinstance(value, str)
    if input_type == "number":
        return type(value) is int or isinstance(value, float)
    if input_type == "boolean":
        return isinstance(value, bool)
    if not isinstance(value, list):
        return False
    if input_type == "string[]":
        return all(isinstance(item, str) for item in value)
    if input_type == "number[]":
        return all(type(item) is int or isinstance(item, float) for item in value)
    return all(isinstance(item, bool) for item in value)


CatalogWord = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9.+-]*$")]


PackKey: TypeAlias = Annotated[str, Field(min_length=1, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")]


_VERSION_PART = r"(?:0|[1-9][0-9]{0,8})"
_ENGINE_VERSION = rf"{_VERSION_PART}\.{_VERSION_PART}\.{_VERSION_PART}"
_CLAUSE = rf"(?:>=|<=|==|=|>|<)?{_ENGINE_VERSION}"
_ENGINE_RANGE = rf"^{_CLAUSE}(?:(?: +| *, *){_CLAUSE})*$"


def _version_number(version: str) -> int:
    # Each component has at most nine digits. Adjacent releases are one unit apart.
    major, minor, patch = map(int, version.split("."))
    return (major * 10**9 + minor) * 10**9 + patch


def _engine_bounds(constraint: str) -> tuple[int, int]:
    lower, upper = 0, 10**27 - 1
    for clause in re.split("[ ,]+", constraint):
        version = clause.lstrip("<>=")
        operator = clause.removesuffix(version)
        number = _version_number(version)
        if operator not in ("<", "<="):
            lower = max(lower, number + (operator == ">"))
        if operator not in (">", ">="):
            upper = min(upper, number - (operator == "<"))
    if lower > upper:
        raise ValueError("engine range must allow at least one release")
    return lower, upper


class PackInfo(ContractModel):
    title: str = Field(min_length=1)
    version: str = Field(min_length=1)
    description: str | None = None
    purpose: CatalogWord | None = None
    summary: str | None = Field(default=None, min_length=1)
    languages: list[CatalogWord] = Field(default_factory=list)
    frameworks: list[CatalogWord] = Field(default_factory=list)
    tags: list[CatalogWord] = Field(default_factory=list)
    lifecycle: Literal["stable", "preview", "experimental", "deprecated"] | None = None
    deprecation: str | None = Field(default=None, pattern=r"\S")
    replacement: PackKey | None = None
    engine: str | None = Field(default=None, pattern=_ENGINE_RANGE)

    @field_validator("lifecycle", "deprecation", "replacement", "engine")
    @classmethod
    def reject_null_metadata(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("omit unspecified pack metadata instead of setting it to null")
        return value

    @model_validator(mode="after")
    def validate_support(self) -> Self:
        if self.lifecycle != "deprecated" and (self.deprecation or self.replacement):
            raise ValueError("deprecation and replacement require lifecycle: deprecated")
        if self.engine is not None:
            _engine_bounds(self.engine)
        return self

    def supports_engine(self, version: str) -> bool | None:
        """Return declared support, or None for missing metadata or an unknown release."""
        if self.engine is None or not re.fullmatch(_ENGINE_VERSION, version):
            return None
        lower, upper = _engine_bounds(self.engine)
        return lower <= _version_number(version) <= upper

    @model_serializer(mode="wrap")
    def omit_unknown_support(self, handler: SerializerFunctionWrapHandler) -> object:
        # Preserve the serialized pack and its digest when no support was declared.
        value = handler(self)
        for field in ("lifecycle", "deprecation", "replacement", "engine"):
            if value.get(field) is None:
                value.pop(field, None)
        return value


class PackPlugin(ContractModel):
    name: str = Field(min_length=1, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    version: str | None = Field(default=None, min_length=1)
    extensions: list[str] | None = None

    @field_validator("extensions")
    @classmethod
    def validate_extensions(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("renderer extensions must not be empty")
        if len(value) != len(set(value)):
            raise ValueError("renderer extensions must be unique")
        for extension in value:
            if _EXTENSION_PATTERN.fullmatch(extension) is None:
                raise ValueError("renderer extensions must be terminal suffixes beginning with '.'")
        return value


# Internal source compatibility for code that only names the contract class;
# the manifest spelling is `plugins`.
PackRequirement = PackPlugin


class PackInputDeclaration(ContractModel):
    selected: RegistryKey | None = None
    """A read-only boolean indicating whether the named selection has any subjects."""
    type: PackInputType
    required: bool = False
    description: str | None = Field(default=None, min_length=1)
    default: PackInputValue | None = None
    allowed: list[PackInputValue] | None = None

    @model_validator(mode="after")
    def validate_constraints(self) -> Self:
        if self.selected is not None and (
            self.type != "boolean"
            or self.required
            or self.default is not None
            or self.allowed is not None
        ):
            raise ValueError("a selection-derived input must be a boolean without overrides")
        if self.default is not None and not _matches_input_type(self.default, self.type):
            raise ValueError(f"default does not match declared type {self.type!r}")
        if self.allowed is not None:
            if not self.allowed:
                raise ValueError("allowed values must not be empty")
            for item in self.allowed:
                if not _matches_input_type(item, self.type):
                    raise ValueError(f"allowed value does not match declared type {self.type!r}")
            if self.default is not None and self.default not in self.allowed:
                raise ValueError("default must be one of the allowed values")
        return self
