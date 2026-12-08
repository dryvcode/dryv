from __future__ import annotations

from typing import Literal, Self

from pydantic import Field, model_validator

from dryv.engine.contracts.semantic.common import ContractModel


class AuthorLanguage(ContractModel):
    id: str = Field(min_length=1)
    extensions: list[str] = Field(default_factory=list)


class AuthorVersionSupport(ContractModel):
    supported: str = Field(min_length=1)


class AuthorPackage(ContractModel):
    ecosystem: str = Field(min_length=1)
    package: str = Field(min_length=1)
    versions: AuthorVersionSupport


class AuthorCompiler(ContractModel):
    ecosystem: str = Field(min_length=1)
    package: str = Field(min_length=1)
    version: str = Field(min_length=1)
    executable: str = Field(min_length=1)
    author_compatibility: str = Field(
        validation_alias="authorCompatibility",
        serialization_alias="authorCompatibility",
        min_length=1,
    )


class AuthorProtocol(ContractModel):
    name: Literal["dryv-authoring"]
    versions: list[str] = Field(min_length=1)


class AuthorRuntimeIR(ContractModel):
    emits: list[str] = Field(min_length=1)


class AuthorExecution(ContractModel):
    transport: Literal["stdio"]
    framing: Literal["jsonl"]


class AuthorProjectRuntime(ContractModel):
    required: bool
    discovery: Literal["compiler"]


class AuthorCapabilities(ContractModel):
    streaming: bool
    batching: bool
    source_locations: bool = Field(
        validation_alias="sourceLocations", serialization_alias="sourceLocations"
    )


class AuthorManifest(ContractModel):
    kind: Literal["dryv.author"]
    manifest_version: Literal[1] = Field(
        validation_alias="manifestVersion", serialization_alias="manifestVersion"
    )
    id: str = Field(min_length=1)
    version: str = Field(min_length=1)
    language: AuthorLanguage
    author: AuthorPackage
    compiler: AuthorCompiler
    protocol: AuthorProtocol
    runtime_ir: AuthorRuntimeIR = Field(
        validation_alias="runtimeIR", serialization_alias="runtimeIR"
    )
    execution: AuthorExecution
    project_runtime: AuthorProjectRuntime = Field(
        validation_alias="projectRuntime", serialization_alias="projectRuntime"
    )
    capabilities: AuthorCapabilities

    @model_validator(mode="after")
    def validate_lists(self) -> Self:
        if len(set(self.language.extensions)) != len(self.language.extensions):
            raise ValueError("language extensions must not contain duplicates")
        if len(set(self.protocol.versions)) != len(self.protocol.versions):
            raise ValueError("authoring protocol versions must not contain duplicates")
        if len(set(self.runtime_ir.emits)) != len(self.runtime_ir.emits):
            raise ValueError("Runtime IR versions must not contain duplicates")
        return self
