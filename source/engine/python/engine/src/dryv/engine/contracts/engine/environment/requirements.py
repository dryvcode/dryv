from __future__ import annotations

from typing import Annotated, Literal, TypeAlias

from pydantic import Field

from dryv.engine.contracts.semantic.common import ContractModel

from .common import PackageScope, ProviderKind
from .resources import EnvironmentResource, ResourcePath


class EnvironmentRequirementBase(ContractModel):
    requirement_id: str = Field(
        validation_alias="requirementId", serialization_alias="requirementId", min_length=1
    )
    reason: str = Field(min_length=1)
    approval_required: bool = Field(
        default=False, validation_alias="approvalRequired", serialization_alias="approvalRequired"
    )


class ResourceReadRequirement(EnvironmentRequirementBase):
    operation: Literal["resource.read"] = "resource.read"
    path: ResourcePath
    expected_kind: Literal["text", "binary", "any"] = Field(
        default="text", validation_alias="expectedKind", serialization_alias="expectedKind"
    )


class ResourceStatRequirement(EnvironmentRequirementBase):
    operation: Literal["resource.stat"] = "resource.stat"
    path: ResourcePath


class ResourceListRequirement(EnvironmentRequirementBase):
    operation: Literal["resource.list"] = "resource.list"
    path: ResourcePath
    recursive: bool = False


class PackageInspectRequirement(EnvironmentRequirementBase):
    operation: Literal["package.inspect"] = "package.inspect"
    ecosystem: str = Field(min_length=1)
    package: str = Field(min_length=1)
    version_constraint: str = Field(
        validation_alias="versionConstraint", serialization_alias="versionConstraint", min_length=1
    )
    scope: PackageScope
    workspace: str | None = Field(default=None, min_length=1)
    """The project-relative directory the package belongs to (an authoring source's directory); the client
    installs in the nearest package directory at or above it, and at the project root when none is."""


class PackageInstallRequirement(EnvironmentRequirementBase):
    operation: Literal["package.install"] = "package.install"
    ecosystem: str = Field(min_length=1)
    package: str = Field(min_length=1)
    version_constraint: str = Field(
        validation_alias="versionConstraint", serialization_alias="versionConstraint", min_length=1
    )
    scope: PackageScope
    workspace: str | None = Field(default=None, min_length=1)
    """The project-relative directory the package belongs to (an authoring source's directory); the client
    installs in the nearest package directory at or above it, and at the project root when none is."""
    approval_required: bool = Field(
        default=True, validation_alias="approvalRequired", serialization_alias="approvalRequired"
    )


class ExecutableResolveRequirement(EnvironmentRequirementBase):
    operation: Literal["executable.resolve"] = "executable.resolve"
    executable: str = Field(min_length=1)


class ExecutableVersionRequirement(EnvironmentRequirementBase):
    operation: Literal["executable.version"] = "executable.version"
    executable: str = Field(min_length=1)


class ProviderEnsureRequirement(EnvironmentRequirementBase):
    operation: Literal["provider.ensure"] = "provider.ensure"
    kind: ProviderKind
    implementation: str = Field(min_length=1)
    ecosystem: str = Field(min_length=1)
    package: str = Field(min_length=1)
    version: str = Field(min_length=1)
    executable: str = Field(min_length=1)
    author_version: str | None = Field(
        default=None, validation_alias="authorVersion", serialization_alias="authorVersion"
    )
    author_compatibility: str | None = Field(
        default=None,
        validation_alias="authorCompatibility",
        serialization_alias="authorCompatibility",
    )


class ProcessSpawnRequirement(EnvironmentRequirementBase):
    operation: Literal["process.spawn"] = "process.spawn"
    executable: str = Field(min_length=1)
    arguments: list[str] = Field(default_factory=list)
    working_directory: ResourcePath | None = Field(
        default=None, validation_alias="workingDirectory", serialization_alias="workingDirectory"
    )
    stdin: Literal["inherit", "pipe", "null"] = "pipe"
    stdout: Literal["capture", "stream", "inherit"] = "stream"
    stderr: Literal["capture", "stream", "inherit"] = "stream"


class ProcessCancelRequirement(EnvironmentRequirementBase):
    operation: Literal["process.cancel"] = "process.cancel"
    process_id: str = Field(
        validation_alias="processId", serialization_alias="processId", min_length=1
    )


class ArchivePackRequirement(EnvironmentRequirementBase):
    operation: Literal["archive.pack"] = "archive.pack"
    paths: list[ResourcePath] = Field(min_length=1)
    output: ResourcePath
    format: Literal["zip"] = "zip"


class ArchiveUnpackRequirement(EnvironmentRequirementBase):
    operation: Literal["archive.unpack"] = "archive.unpack"
    archive: ResourcePath
    destination: ResourcePath
    format: Literal["zip"] = "zip"


class WorkspaceApplyRequirement(EnvironmentRequirementBase):
    operation: Literal["workspace.apply"] = "workspace.apply"
    writes: list[EnvironmentResource] = Field(default_factory=list)
    deletes: list[ResourcePath] = Field(default_factory=list)
    approval_required: bool = Field(
        default=True, validation_alias="approvalRequired", serialization_alias="approvalRequired"
    )


class UserApprovalRequirement(EnvironmentRequirementBase):
    operation: Literal["user.approval"] = "user.approval"
    prompt: str = Field(min_length=1)
    choices: list[str] = Field(default_factory=list)
    approval_required: bool = Field(
        default=True, validation_alias="approvalRequired", serialization_alias="approvalRequired"
    )


EnvironmentRequirement: TypeAlias = Annotated[
    ResourceReadRequirement
    | ResourceStatRequirement
    | ResourceListRequirement
    | PackageInspectRequirement
    | PackageInstallRequirement
    | ExecutableResolveRequirement
    | ExecutableVersionRequirement
    | ProviderEnsureRequirement
    | ProcessSpawnRequirement
    | ProcessCancelRequirement
    | ArchivePackRequirement
    | ArchiveUnpackRequirement
    | WorkspaceApplyRequirement
    | UserApprovalRequirement,
    Field(discriminator="operation"),
]
