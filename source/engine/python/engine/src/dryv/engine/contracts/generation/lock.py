"""Resolution reproducibility data written beside a Dryv project."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from dryv.engine.contracts.semantic.common import ContractModel

Digest = str


class DryvLockRoot(ContractModel):
    kind: Literal["project", "pack", "authoring"]
    config_digest: Digest = Field(
        validation_alias="configDigest",
        serialization_alias="configDigest",
        pattern=r"^sha256:[A-Fa-f0-9]{64}$",
    )


class ToolLockRequirements(ContractModel):
    env: list[str] = Field(default_factory=list)


class ToolLock(ContractModel):
    candidate: str = Field(min_length=1)
    command: list[str] = Field(min_length=1)
    version: str = Field(min_length=1)
    requirements: ToolLockRequirements | None = None


class NativeLockEvidence(ContractModel):
    path: str = Field(min_length=1)
    digest: Digest = Field(pattern=r"^sha256:[A-Fa-f0-9]{64}$")


class PackageLock(ContractModel):
    name: str = Field(min_length=1)
    constraint: str = Field(min_length=1)
    resolved: str = Field(min_length=1)
    using: str = Field(min_length=1)
    scope: Literal["runtime", "development"] | None = None
    native_lock: NativeLockEvidence | None = Field(
        default=None, validation_alias="nativeLock", serialization_alias="nativeLock"
    )


class EnvironmentLock(ContractModel):
    tools: dict[str, ToolLock] = Field(default_factory=dict)
    packages: dict[str, PackageLock] = Field(default_factory=dict)


class PackSourceLock(ContractModel):
    type: Literal["local", "git", "package"]
    identity: str | None = Field(default=None, min_length=1)
    revision: str | None = Field(default=None, min_length=1)
    digest: Digest | None = Field(default=None, pattern=r"^sha256:[A-Fa-f0-9]{64}$")


class LockedPack(ContractModel):
    source: PackSourceLock
    pack_digest: Digest = Field(
        validation_alias="packDigest",
        serialization_alias="packDigest",
        pattern=r"^sha256:[A-Fa-f0-9]{64}$",
    )
    pipeline_digest: Digest | None = Field(
        default=None,
        validation_alias="pipelineDigest",
        serialization_alias="pipelineDigest",
        pattern=r"^sha256:[A-Fa-f0-9]{64}$",
    )
    environment: EnvironmentLock | None = None


class LockedAuthoringSource(ContractModel):
    """Reproducibility evidence for one compiled authoring source."""

    ir_digest: Digest = Field(
        validation_alias="irDigest",
        serialization_alias="irDigest",
        pattern=r"^sha256:[A-Fa-f0-9]{64}$",
    )


class LockedSkill(ContractModel):
    """The exact portable release a declared skill resolved to."""

    version: str = Field(min_length=1)
    digest: Digest = Field(pattern=r"^sha256:[A-Fa-f0-9]{64}$")
    requires: list[str] = Field(default_factory=list)


class LockedToolset(ContractModel):
    version: str = Field(min_length=1)


class DryvLock(ContractModel):
    version: str = "dryv.lock/v1alpha1"
    root: DryvLockRoot
    environment: EnvironmentLock | None = None
    authoring: dict[str, LockedAuthoringSource] = Field(default_factory=dict)
    packs: dict[str, LockedPack] = Field(default_factory=dict)
    skills: dict[str, LockedSkill] = Field(default_factory=dict)
    toolsets: dict[str, LockedToolset] = Field(default_factory=dict)
