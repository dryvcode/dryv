from __future__ import annotations

import re
from typing import Literal, Self, TypeAlias

from pydantic import Field, field_validator, model_validator

from dryv.engine.contracts.semantic.common import ContractModel

from .common import ContextKey
from .refs import NeedRef, SelectionRef, TemplateRef

BarrelMode: TypeAlias = Literal["all", "each"]
PlanningRoot: TypeAlias = Literal["subject", "feature", "group", "scope"]
PlanningNameVariant: TypeAlias = Literal[
    "raw",
    "local",
    "qualified",
    "camel",
    "pascal",
    "snake",
    "kebab",
    "constant",
    "title",
    "scoped",
]

_ALLOWED_TOKENS = frozenset(
    f"$({root}.name.{variant})"
    for root in ("subject", "feature", "group", "scope")
    for variant in (
        "raw",
        "local",
        "qualified",
        "camel",
        "pascal",
        "snake",
        "kebab",
        "constant",
        "title",
        "scoped",
    )
)
_TOKEN_PATTERN = re.compile(r"\$\([^()]+\)")

ArtifactOwnership: TypeAlias = Literal["managed", "scaffold"]
"""Managed: Dryv owns the file and regenerates it. Scaffold: created once, then owned by the project."""


def validate_planning_text(value: str, *, path_segment: bool = False) -> str:
    if not value:
        raise ValueError("planning values must not be empty")
    if path_segment and ("/" in value or "\\" in value):
        raise ValueError("planning path values must be one portable segment")
    for token in _TOKEN_PATTERN.findall(value):
        if token not in _ALLOWED_TOKENS:
            raise ValueError(f"unknown planning interpolation token {token!r}")
    remainder = _TOKEN_PATTERN.sub("", value)
    if "$(" in remainder or "$" in remainder or ")" in remainder:
        raise ValueError("malformed planning interpolation")
    return value


def validate_filename_text(value: str, *, allow_name: bool) -> str:
    if not value or "/" in value or "\\" in value:
        raise ValueError("template filename must be one non-empty portable path segment")
    allowed = _ALLOWED_TOKENS | ({"$(name)"} if allow_name else set())
    for token in _TOKEN_PATTERN.findall(value):
        if token not in allowed:
            raise ValueError(f"unknown filename interpolation token {token!r}")
    remainder = _TOKEN_PATTERN.sub("", value)
    if "$(" in remainder or "$" in remainder or ")" in remainder:
        raise ValueError("malformed filename interpolation")
    return value


class TemplateReference(ContractModel):
    ref: TemplateRef = Field(validation_alias="$ref", serialization_alias="$ref")
    members: bool = False
    transitive: bool = False
    """Link every subject the consumer's references reach (through schemas and projection
    sources), not only the ones it references directly."""
    """Also depend on the producer artifacts that represent this template's own subjects.

    An aggregate (for example a group module) uses it to import the files of its members;
    without it an import links only subjects the consumer references."""


class OutputDefinition(ContractModel):
    name: str | None = None
    path: list[str] | None = None
    symbol: str | None = None
    symbols: dict[ContextKey, str] | None = None
    destination: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_-]*$")
    """A named output slot; Usage maps it with ``packs.<key>.destinations.<slot>``.

    Templates without one write to the activation's ``destination``."""

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_planning_text(value, path_segment=True)

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("output.path must contain at least one segment")
        segments = [validate_planning_text(segment, path_segment=True) for segment in value]
        if _TOKEN_PATTERN.search(segments[0]) is None:
            raise ValueError("output.path[0] must contain a planning interpolation")
        return segments

    @field_validator("symbol")
    @classmethod
    def validate_symbol(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_planning_text(value)

    @field_validator("symbols")
    @classmethod
    def validate_symbols(cls, value: dict[ContextKey, str] | None) -> dict[ContextKey, str] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("output.symbols must contain at least one symbol")
        return {key: validate_planning_text(symbol) for key, symbol in value.items()}

    @model_validator(mode="after")
    def validate_shape(self) -> Self:
        if (
            self.name is None
            and self.path is None
            and self.symbol is None
            and self.symbols is None
            and self.destination is None
        ):
            raise ValueError("output must define at least one field")
        return self


class NeedReference(ContractModel):
    """An import resolved through a slot the pack needs (another pack's files)."""

    ref: NeedRef = Field(validation_alias="$ref", serialization_alias="$ref")
    transitive: bool = False
    """Link every subject the consumer's references reach (through schemas and projection
    sources) that the bound pack represents, best effort: unreached kinds are not required."""


ImportReference: TypeAlias = TemplateReference | NeedReference


class SelectionTemplateDefinition(ContractModel):
    when: ContextKey | None = None
    selection: SelectionRef = Field(validation_alias="$ref", serialization_alias="$ref")
    output: OutputDefinition | None = None
    imports: list[ImportReference] | None = None

    @field_validator("imports")
    @classmethod
    def validate_imports(
        cls,
        value: list[ImportReference] | None,
    ) -> list[ImportReference] | None:
        if value is not None and not value:
            raise ValueError("template imports must not be empty")
        if value is not None:
            refs = [item.ref.root for item in value]
            if len(refs) != len(set(refs)):
                raise ValueError("template imports must be unique")
        return value


class ExportTemplateDefinition(ContractModel):
    when: ContextKey | None = None
    output: OutputDefinition | None = None
    barrel: BarrelMode = "all"
    exports: list[TemplateReference]

    @field_validator("exports")
    @classmethod
    def validate_exports(cls, value: list[TemplateReference]) -> list[TemplateReference]:
        if not value:
            raise ValueError("template exports must not be empty")
        if any(item.members for item in value):
            raise ValueError("members applies to imports, not exports")
        refs = [item.ref.root for item in value]
        if len(refs) != len(set(refs)):
            raise ValueError("template exports must be unique")
        return value


class GlobalTemplateDefinition(ContractModel):
    when: ContextKey | None = None
    output: OutputDefinition | None = None


TemplateDefinition: TypeAlias = (
    SelectionTemplateDefinition | ExportTemplateDefinition | GlobalTemplateDefinition
)
