from __future__ import annotations

from pathlib import PurePosixPath
from typing import Annotated, Literal, TypeAlias

from pydantic import AfterValidator, Field, model_validator

from dryv.engine.contracts.semantic.common import ContractModel


def _validate_usage_path(value: str) -> str:
    if not value.strip():
        raise ValueError("usage path must not be empty")
    if "\\" in value:
        raise ValueError("usage paths must use '/' as the portable separator")
    path = PurePosixPath(value)
    if path.is_absolute():
        raise ValueError("usage paths must be project-relative")
    if ".." in path.parts:
        raise ValueError("usage paths must not traverse outside the project")
    if str(path) in {"", "."}:
        raise ValueError("usage path must name a resource")
    return value


UsagePath: TypeAlias = Annotated[str, AfterValidator(_validate_usage_path)]


class IRSource(ContractModel):
    type: Literal["ir"]
    path: UsagePath


AuthorSourceType: TypeAlias = Literal["typescript", "python"]


class AuthorSource(ContractModel):
    type: AuthorSourceType
    path: UsagePath
    entrypoint: UsagePath

    @model_validator(mode="after")
    def validate_entrypoint_inside_boundary(self) -> AuthorSource:
        boundary = PurePosixPath(self.path)
        entrypoint = PurePosixPath(self.entrypoint)
        if entrypoint.is_absolute() or ".." in entrypoint.parts:
            raise ValueError("authoring entrypoint must be relative to the source boundary")
        resolved = boundary / entrypoint
        if ".." in resolved.parts:
            raise ValueError("authoring entrypoint must resolve inside the source boundary")
        return self

    @property
    def backend(self) -> str:
        return {
            "python": "dryv.python",
            "typescript": "dryv.typescript",
        }[self.type]

    @property
    def effective_entrypoint(self) -> str:
        return str(PurePosixPath(self.path) / self.entrypoint)


UsageSource: TypeAlias = IRSource | AuthorSource


class LocalPackSource(ContractModel):
    path: UsagePath


class GitPackSource(ContractModel):
    repository: str = Field(min_length=1)
    ref: str = Field(min_length=1)
    root: UsagePath | None = None


PackSource: TypeAlias = LocalPackSource | GitPackSource


class UsageSources(ContractModel):
    authoring: dict[str, UsageSource] = Field(default_factory=dict)
    packs: dict[str, PackSource] = Field(default_factory=dict)
