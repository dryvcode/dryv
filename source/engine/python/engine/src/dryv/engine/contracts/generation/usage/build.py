from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any, Literal, TypeAlias

from pydantic import (
    Field,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

from dryv.engine.contracts.semantic.common import ContractModel

from .common import AuthoringSourceRef

CacheMode: TypeAlias = Literal["reuse", "refresh", "disabled"]
BuildAction: TypeAlias = Literal["plan", "generate"]
RuntimeIRFormat: TypeAlias = Literal["yaml", "json", "jsonl"]


class Destination(ContractModel):
    path: str = Field(min_length=1)

    @field_validator("path")
    @classmethod
    def validate_project_relative_path(cls, value: str) -> str:
        path = PurePosixPath(value)
        if path.is_absolute():
            raise ValueError("destination paths must be project-relative")
        if ".." in path.parts:
            raise ValueError("destination paths must not escape the project root")
        return value


class UsageActionRef(ContractModel):
    ref: str = Field(
        validation_alias="$ref", serialization_alias="$ref", pattern=r"^#/actions/[a-z][a-z0-9-]*$"
    )


ImportExtension: TypeAlias = Literal["keep", "strip"]


class ImportAddressing(ContractModel):
    """How generated code addresses another planned file: ``prefix`` + its path from a root.

    ``root`` is relative to the destination; ``path`` is relative to the project, so one alias
    (for example ``#/`` for ``src``) can serve every destination beneath it. ``separator``
    and ``extension`` shape module-style addresses (``app.users.models``,
    ``crate::users::models``).
    """

    root: str | None = Field(default=None, min_length=1)
    path: str | None = Field(default=None, min_length=1)
    prefix: str = Field(min_length=1)
    separator: str = Field(default="/", min_length=1)
    extension: ImportExtension = "keep"

    @field_validator("root", "path")
    @classmethod
    def validate_relative(cls, value: str | None) -> str | None:
        if value is None:
            return None
        candidate = PurePosixPath(value)
        if candidate.is_absolute() or ".." in candidate.parts or "\\" in value:
            raise ValueError("destination import root must be project-relative")
        if value in {"", ".", ".."}:
            raise ValueError("destination import root must name a relative directory")
        return value

    @model_validator(mode="after")
    def validate_one_root(self) -> ImportAddressing:
        if (self.root is None) == (self.path is None):
            raise ValueError("imports needs exactly one of root (destination-relative) or path")
        return self


class CodeDestination(Destination):
    choose: dict[str, str] = Field(default_factory=dict)
    actions: list[UsageActionRef] = Field(default_factory=list)
    imports: ImportAddressing | None = None


class IRDestination(Destination):
    name: str = Field(default="dryv.ir", min_length=1)
    formats: list[RuntimeIRFormat] = Field(default_factory=list)
    authoring: AuthoringSourceRef | None = None
    """Which declared authoring source this destination holds the compiled IR of."""

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if "/" in value or "\\" in value:
            raise ValueError("IR destination name must be a base filename")
        if value in {"", ".", ".."}:
            raise ValueError("IR destination name must be a base filename")
        return value

    @property
    def resolved_formats(self) -> tuple[RuntimeIRFormat, ...]:
        return tuple(self.formats or ["yaml", "json", "jsonl"])


class DestinationSet(ContractModel):
    ir: dict[str, IRDestination] = Field(default_factory=dict)
    code: dict[str, CodeDestination] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def normalize_flat_code_destinations(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        raw = dict(value)
        if "code" in raw:
            raise ValueError("code destinations are declared directly under destinations")
        ir = raw.pop("ir", {})
        return {"ir": ir, "code": raw}

    @model_serializer(mode="wrap")
    def serialize_flat_code_destinations(
        self, handler: SerializerFunctionWrapHandler
    ) -> dict[str, Any]:
        """Serialize in the public shape: code destinations sit beside ``ir``."""
        data = handler(self)
        code = data.pop("code", {})
        return {"ir": data.get("ir", {}), **code}


class IRDestinationRef(ContractModel):
    ref: str = Field(
        validation_alias="$ref", serialization_alias="$ref", pattern=r"^#/destinations/ir/[^/]+$"
    )


class CodeDestinationRef(ContractModel):
    ref: str = Field(
        validation_alias="$ref", serialization_alias="$ref", pattern=r"^#/destinations/[^/]+$"
    )
    root: list[str] = Field(default_factory=list)

    @field_validator("ref")
    @classmethod
    def validate_not_ir_destination(cls, value: str) -> str:
        if value == "#/destinations/ir":
            raise ValueError("code destination references must not target the IR destination group")
        return value

    @field_validator("root")
    @classmethod
    def validate_root(cls, value: list[str]) -> list[str]:
        for segment in value:
            path = PurePosixPath(segment)
            if (
                not segment
                or "/" in segment
                or "\\" in segment
                or path.is_absolute()
                or segment in {".", ".."}
                or ".." in path.parts
            ):
                raise ValueError(
                    "activation destination root must use portable relative path segments"
                )
        return value


class BuildSelection(ContractModel):
    apps: list[str] = Field(default_factory=list)
    packs: list[str] = Field(default_factory=list)
    stores: list[str] = Field(default_factory=list)
    with_dependencies: bool = False


class BuildSettings(ContractModel):
    selection: BuildSelection = Field(default_factory=BuildSelection)
    cache: CacheMode = "reuse"
    default_action: BuildAction = Field(
        default="generate", validation_alias="default_action", serialization_alias="default_action"
    )
