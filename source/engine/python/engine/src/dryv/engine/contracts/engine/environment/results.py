from __future__ import annotations

from typing import Annotated, Literal, TypeAlias

from pydantic import Field

from dryv.engine.contracts.semantic.common import ContractModel

from .capabilities import ExecutableFact, PackageFact, ProviderFact
from .common import EnvironmentFailureStatus, EnvironmentOperation
from .resources import EnvironmentResource, ResourcePath


class ResourceEntry(ContractModel):
    path: ResourcePath
    kind: Literal["file", "directory"]


class ResourceReadResult(ContractModel):
    operation: Literal["resource.read"] = "resource.read"
    resource: EnvironmentResource


class ResourceStatResult(ContractModel):
    operation: Literal["resource.stat"] = "resource.stat"
    path: ResourcePath
    exists: bool
    kind: Literal["text", "binary", "directory"] | None = None
    size: int | None = Field(default=None, ge=0)


class ResourceListResult(ContractModel):
    operation: Literal["resource.list"] = "resource.list"
    path: ResourcePath
    entries: list[ResourceEntry] = Field(default_factory=list)


class PackageInspectResult(ContractModel):
    operation: Literal["package.inspect"] = "package.inspect"
    fact: PackageFact


class PackageInstallResult(ContractModel):
    operation: Literal["package.install"] = "package.install"
    fact: PackageFact


class ExecutableResolveResult(ContractModel):
    operation: Literal["executable.resolve"] = "executable.resolve"
    fact: ExecutableFact


class ExecutableVersionResult(ContractModel):
    operation: Literal["executable.version"] = "executable.version"
    fact: ExecutableFact


class ProviderEnsureResult(ContractModel):
    operation: Literal["provider.ensure"] = "provider.ensure"
    fact: ProviderFact


class ProcessSpawnResult(ContractModel):
    operation: Literal["process.spawn"] = "process.spawn"
    process_id: str = Field(
        validation_alias="processId", serialization_alias="processId", min_length=1
    )


class ProcessCancelResult(ContractModel):
    operation: Literal["process.cancel"] = "process.cancel"
    process_id: str = Field(
        validation_alias="processId", serialization_alias="processId", min_length=1
    )
    cancelled: bool


class ArchivePackResult(ContractModel):
    operation: Literal["archive.pack"] = "archive.pack"
    archive: EnvironmentResource


class ArchiveUnpackResult(ContractModel):
    operation: Literal["archive.unpack"] = "archive.unpack"
    resources: list[EnvironmentResource] = Field(default_factory=list)


class WorkspaceApplyResult(ContractModel):
    operation: Literal["workspace.apply"] = "workspace.apply"
    applied: list[ResourcePath] = Field(default_factory=list)


class UserApprovalResult(ContractModel):
    operation: Literal["user.approval"] = "user.approval"
    approved: bool
    choice: str | None = None


EnvironmentSuccessResult: TypeAlias = Annotated[
    ResourceReadResult
    | ResourceStatResult
    | ResourceListResult
    | PackageInspectResult
    | PackageInstallResult
    | ExecutableResolveResult
    | ExecutableVersionResult
    | ProviderEnsureResult
    | ProcessSpawnResult
    | ProcessCancelResult
    | ArchivePackResult
    | ArchiveUnpackResult
    | WorkspaceApplyResult
    | UserApprovalResult,
    Field(discriminator="operation"),
]


class EnvironmentFailure(ContractModel):
    operation: EnvironmentOperation
    status: EnvironmentFailureStatus
    message: str = Field(min_length=1)
