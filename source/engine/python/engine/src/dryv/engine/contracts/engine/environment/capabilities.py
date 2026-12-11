from __future__ import annotations

from pydantic import Field, model_validator

from dryv.engine.contracts.semantic.common import ContractModel

from .common import ENVIRONMENT_PROTOCOL_VERSION, EnvironmentOperation, PackageScope, ProviderKind


class EnvironmentCapabilities(ContractModel):
    protocol_version: str = Field(
        default=ENVIRONMENT_PROTOCOL_VERSION,
        validation_alias="protocolVersion",
        serialization_alias="protocolVersion",
        min_length=1,
    )
    operations: list[EnvironmentOperation] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_operations(self) -> EnvironmentCapabilities:
        if len(set(self.operations)) != len(self.operations):
            raise ValueError("environment operations must not contain duplicates")
        if self.operations != sorted(self.operations):
            raise ValueError("environment operations must be sorted")
        return self


class PackageFact(ContractModel):
    ecosystem: str = Field(min_length=1)
    package: str = Field(min_length=1)
    scope: PackageScope
    installed: bool
    version: str | None = None
    version_constraint: str | None = Field(
        default=None, validation_alias="versionConstraint", serialization_alias="versionConstraint"
    )
    satisfies_constraint: bool | None = Field(
        default=None,
        validation_alias="satisfiesConstraint",
        serialization_alias="satisfiesConstraint",
    )


class ExecutableFact(ContractModel):
    executable: str = Field(min_length=1)
    resolved_path: str | None = Field(
        default=None, validation_alias="resolvedPath", serialization_alias="resolvedPath"
    )
    version: str | None = None


class ProviderFact(ContractModel):
    kind: ProviderKind
    implementation: str = Field(min_length=1)
    version: str = Field(min_length=1)
    executable: str = Field(min_length=1)
    ready: bool
    author_version: str | None = Field(
        default=None, validation_alias="authorVersion", serialization_alias="authorVersion"
    )
    author_compatibility: str | None = Field(
        default=None,
        validation_alias="authorCompatibility",
        serialization_alias="authorCompatibility",
    )
    author_compatible: bool | None = Field(
        default=None, validation_alias="authorCompatible", serialization_alias="authorCompatible"
    )


class EnvironmentReport(ContractModel):
    session_id: str = Field(
        validation_alias="sessionId", serialization_alias="sessionId", min_length=1
    )
    build_id: str = Field(validation_alias="buildId", serialization_alias="buildId", min_length=1)
    capabilities: EnvironmentCapabilities
    packages: list[PackageFact] = Field(default_factory=list)
    executables: list[ExecutableFact] = Field(default_factory=list)
    providers: list[ProviderFact] = Field(default_factory=list)
