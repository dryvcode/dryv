from __future__ import annotations

from pydantic import Field

from dryv.engine.contracts.semantic.common import ContractModel


class AuthoringExecutionPlan(ContractModel):
    implementation: str = Field(min_length=1)
    source_boundary: str = Field(
        validation_alias="sourceBoundary", serialization_alias="sourceBoundary", min_length=1
    )
    entrypoint: str = Field(min_length=1)
    author_ecosystem: str = Field(
        validation_alias="authorEcosystem", serialization_alias="authorEcosystem", min_length=1
    )
    author_package: str = Field(
        validation_alias="authorPackage", serialization_alias="authorPackage", min_length=1
    )
    author_version: str = Field(
        validation_alias="authorVersion", serialization_alias="authorVersion", min_length=1
    )
    compiler_ecosystem: str = Field(
        validation_alias="compilerEcosystem", serialization_alias="compilerEcosystem", min_length=1
    )
    compiler_package: str = Field(
        validation_alias="compilerPackage", serialization_alias="compilerPackage", min_length=1
    )
    compiler_version: str = Field(
        validation_alias="compilerVersion", serialization_alias="compilerVersion", min_length=1
    )
    compiler_executable: str = Field(
        validation_alias="compilerExecutable",
        serialization_alias="compilerExecutable",
        min_length=1,
    )
    authoring_protocol_version: str = Field(
        validation_alias="authoringProtocolVersion",
        serialization_alias="authoringProtocolVersion",
        min_length=1,
    )
    runtime_ir_version: str = Field(
        validation_alias="runtimeIRVersion", serialization_alias="runtimeIRVersion", min_length=1
    )
