from __future__ import annotations

from pathlib import PurePosixPath
from typing import Annotated, Literal, TypeAlias

from pydantic import AfterValidator, Field, model_validator

from dryv.engine.contracts.semantic.common import ContractModel


def _validate_logical_path(value: str) -> str:
    if not value.strip():
        raise ValueError("logical path must not be empty")
    if "\\" in value:
        raise ValueError("logical paths must use '/' as the portable separator")

    path = PurePosixPath(value)
    if path.is_absolute():
        raise ValueError("logical path must be relative")
    if ".." in path.parts:
        raise ValueError("logical path must not traverse outside its workspace")
    if str(path) in {"", "."}:
        raise ValueError("logical path must name a file or directory")
    return value


LogicalPath: TypeAlias = Annotated[str, AfterValidator(_validate_logical_path)]


class TextFile(ContractModel):
    kind: Literal["text"] = "text"
    path: LogicalPath
    content: str


class BinaryFile(ContractModel):
    kind: Literal["binary"] = "binary"
    path: LogicalPath
    content: bytes


VirtualFile: TypeAlias = Annotated[TextFile | BinaryFile, Field(discriminator="kind")]


class VirtualWorkspace(ContractModel):
    files: list[VirtualFile] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_unique_paths(self) -> VirtualWorkspace:
        seen: set[str] = set()
        duplicates: set[str] = set()
        for file in self.files:
            if file.path in seen:
                duplicates.add(file.path)
            seen.add(file.path)
        if duplicates:
            paths = ", ".join(sorted(duplicates))
            raise ValueError(f"workspace contains duplicate logical paths: {paths}")
        return self
