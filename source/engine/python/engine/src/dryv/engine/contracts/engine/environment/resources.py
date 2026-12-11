from __future__ import annotations

from pathlib import PurePosixPath
from typing import Annotated, Literal, TypeAlias

from pydantic import AfterValidator, Field

from dryv.engine.contracts.semantic.common import ContractModel


def _validate_resource_path(value: str) -> str:
    if not value.strip():
        raise ValueError("resource path must not be empty")
    if "\\" in value:
        raise ValueError("resource paths must use '/' as the portable separator")
    path = PurePosixPath(value)
    if path.is_absolute():
        raise ValueError("resource path must be relative")
    if ".." in path.parts:
        raise ValueError("resource path must not traverse outside its workspace")
    if str(path) in {"", "."}:
        raise ValueError("resource path must name a file or directory")
    return value


ResourcePath: TypeAlias = Annotated[str, AfterValidator(_validate_resource_path)]


class EnvironmentTextResource(ContractModel):
    kind: Literal["text"] = "text"
    path: ResourcePath
    content: str


class EnvironmentBinaryResource(ContractModel):
    kind: Literal["binary"] = "binary"
    path: ResourcePath
    content: bytes


EnvironmentResource: TypeAlias = Annotated[
    EnvironmentTextResource | EnvironmentBinaryResource,
    Field(discriminator="kind"),
]
