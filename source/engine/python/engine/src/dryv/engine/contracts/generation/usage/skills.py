"""Skill and toolset selections of a project. Activation and permissions stay with the client."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Annotated, Self, TypeAlias

from pydantic import AfterValidator, Field, StringConstraints, model_validator

from dryv.engine.contracts.semantic.common import ContractModel


def _project_path(value: str) -> str:
    if (
        PurePosixPath(value).is_absolute()
        or "\\" in value
        or (len(value) > 1 and value[1] == ":")
        or any(part in {"", ".", ".."} for part in value.split("/"))
    ):
        raise ValueError("skill paths must be portable and project-relative")
    return value


ProjectPath: TypeAlias = Annotated[str, AfterValidator(_project_path)]
SkillName: TypeAlias = Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9_-]*$")]
Text: TypeAlias = Annotated[str, StringConstraints(min_length=1)]


class VersionedReference(ContractModel):
    id: Text
    version: Text


class LocalSkillReference(ContractModel):
    path: ProjectPath


class ToolReference(ContractModel):
    provider: Text
    name: Text
    as_: Text | None = Field(default=None, validation_alias="as", serialization_alias="as")


class Toolset(ContractModel):
    includes: list[VersionedReference] = Field(default_factory=list)
    capabilities: list[Text] = Field(default_factory=list)
    tools: list[ToolReference] = Field(default_factory=list)


class SkillDeclarations(ContractModel):
    """The content of a referenced skills file."""

    use: dict[SkillName, VersionedReference | LocalSkillReference] = Field(default_factory=dict)
    toolsets: dict[SkillName, Toolset] = Field(default_factory=dict)


class ProjectSkills(SkillDeclarations):
    """Inline declarations, or a pointer to one file that holds them."""

    file: ProjectPath | None = None

    @model_validator(mode="after")
    def one_form(self) -> Self:
        if self.file is not None and (self.use or self.toolsets):
            raise ValueError("skills declares either file or use and toolsets")
        return self
