from __future__ import annotations

from typing import Literal, TypeAlias

from pydantic import Field

from dryv.engine.contracts.authoring import AUTHORING_PROTOCOL_VERSION
from dryv.engine.contracts.engine.environment.common import ENVIRONMENT_PROTOCOL_VERSION
from dryv.engine.contracts.semantic.common import ContractModel

from .requests import ENGINE_CONTRACT_VERSION

EngineOperation: TypeAlias = Literal["prepare", "validate", "plan", "generate"]
EngineWorkflow: TypeAlias = Literal[
    "project.validate",
    "project.plan",
    "project.generate",
    "pack.validate",
    "pack.test",
    "author.validate",
    "author.test",
]
DocumentFamilyName: TypeAlias = Literal["ir", "pack", "usage"]
WorkspaceFileKind: TypeAlias = Literal["text", "binary"]


def _default_operations() -> list[EngineOperation]:
    """Internal protocol operations used for Engine/API negotiation."""
    return ["prepare", "validate", "plan", "generate"]


def _default_workflows() -> list[EngineWorkflow]:
    """Product-level semantic workflows the Engine currently supports."""
    return ["project.validate", "project.plan", "project.generate"]


def _default_documents() -> list[SupportedDocument]:
    return [
        SupportedDocument(family="ir", version="dryv.ir/v1alpha1"),
        SupportedDocument(family="pack", version="dryv.pack/v1alpha1"),
        SupportedDocument(family="usage", version="dryv/v1alpha1"),
    ]


def _default_workspace_file_kinds() -> list[WorkspaceFileKind]:
    return ["text", "binary"]


def _default_environment_protocol_versions() -> list[str]:
    return [ENVIRONMENT_PROTOCOL_VERSION]


def _default_authoring_protocol_versions() -> list[str]:
    return [AUTHORING_PROTOCOL_VERSION]


def _default_runtime_ir_versions() -> list[str]:
    return ["dryv.ir/v1alpha1"]


class SupportedDocument(ContractModel):
    family: DocumentFamilyName
    version: str = Field(min_length=1)


class EngineCapabilities(ContractModel):
    contract_version: Literal["dryv.engine/v1alpha1"] = ENGINE_CONTRACT_VERSION
    engine_version: str = Field(min_length=1)
    workflows: list[EngineWorkflow] = Field(default_factory=_default_workflows)
    operations: list[EngineOperation] = Field(default_factory=_default_operations)
    documents: list[SupportedDocument] = Field(default_factory=_default_documents)
    workspace_file_kinds: list[WorkspaceFileKind] = Field(
        default_factory=_default_workspace_file_kinds,
        validation_alias="workspaceFileKinds",
        serialization_alias="workspaceFileKinds",
    )
    environment_protocol_versions: list[str] = Field(
        default_factory=_default_environment_protocol_versions,
        validation_alias="environmentProtocolVersions",
        serialization_alias="environmentProtocolVersions",
    )
    authoring_protocol_versions: list[str] = Field(
        default_factory=_default_authoring_protocol_versions,
        validation_alias="authoringProtocolVersions",
        serialization_alias="authoringProtocolVersions",
    )
    runtime_ir_versions: list[str] = Field(
        default_factory=_default_runtime_ir_versions,
        validation_alias="runtimeIRVersions",
        serialization_alias="runtimeIRVersions",
    )
