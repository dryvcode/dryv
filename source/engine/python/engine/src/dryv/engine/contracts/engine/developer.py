from __future__ import annotations

from typing import Literal

from pydantic import Field

from dryv.engine.contracts.generation.packs.selection import SelectionScope, SelectionSubject
from dryv.engine.contracts.semantic.common import ContractModel

from .files import LogicalPath, VirtualWorkspace
from .results import Diagnostic, ResolvedAction


class PackDeveloperRequest(ContractModel):
    request_id: str = Field(min_length=1)
    workspace: VirtualWorkspace
    pack_root: LogicalPath = "pack"
    scenario: str = Field(default="complete", min_length=1)


class PackDeveloperPlugin(ContractModel):
    name: str = Field(min_length=1)
    version: str | None = Field(default=None, min_length=1)
    extensions: list[str] = Field(default_factory=list)


class PackDeveloperResource(ContractModel):
    path: str = Field(min_length=1)
    output_path: str = Field(min_length=1)
    template: str | None = Field(default=None, min_length=1)
    mode: Literal["raw", "rendered"]
    renderer: str | None = Field(default=None, min_length=1)
    renderer_extension: str | None = Field(default=None, min_length=1)
    kind: Literal["text", "binary"]
    ownership: Literal["managed", "scaffold"] = "managed"
    byte_length: int = Field(ge=0)


class PackDeveloperIgnoredResource(ContractModel):
    path: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class PackDeveloperArtifact(ContractModel):
    id: str = Field(min_length=1)
    path: LogicalPath
    kind: Literal["text", "binary"]
    ownership: Literal["managed", "scaffold"] = "managed"
    content: str
    encoding: Literal["text", "base64"]
    pack: str = Field(min_length=1)
    artifact: str = Field(min_length=1)
    role: str = Field(min_length=1)


class PackDeveloperSubject(ContractModel):
    ref: str = Field(min_length=1)
    matched: bool
    failed_predicate: str | None = None


class PackDeveloperSelection(ContractModel):
    """Why one selection did or did not match each scenario subject of its type."""

    key: str = Field(min_length=1)
    subject: SelectionSubject
    scope: SelectionScope
    templates: list[str] = Field(default_factory=list)
    context_roots: list[str] = Field(default_factory=list)
    subjects: list[PackDeveloperSubject] = Field(default_factory=list)


class PackDeveloperResult(ContractModel):
    request_id: str = Field(min_length=1)
    valid: bool
    pack_key: str | None = None
    scenario: str = Field(min_length=1)
    source: str | None = None
    file_count: int = Field(default=0, ge=0)
    raw_file_count: int = Field(default=0, ge=0)
    rendered_file_count: int = Field(default=0, ge=0)
    ignored_file_count: int = Field(default=0, ge=0)
    planned_artifact_count: int = Field(default=0, ge=0)
    source_byte_count: int = Field(default=0, ge=0)
    resources: list[PackDeveloperResource] = Field(default_factory=list)
    ignored_resources: list[PackDeveloperIgnoredResource] = Field(default_factory=list)
    plugins: list[PackDeveloperPlugin] = Field(default_factory=list)
    executables: list[str] = Field(default_factory=list)
    selections: list[PackDeveloperSelection] = Field(default_factory=list)
    diagnostics: list[Diagnostic] = Field(default_factory=list)


class PackDeveloperTestResult(PackDeveloperResult):
    generated_artifact_count: int = Field(default=0, ge=0)
    resolved_action_count: int = Field(default=0, ge=0)
    artifacts: list[PackDeveloperArtifact] = Field(default_factory=list)
    actions: list[ResolvedAction] = Field(default_factory=list)


class AuthorDeveloperRequest(ContractModel):
    request_id: str = Field(min_length=1)
    manifest: str = Field(min_length=1)


class AuthorDeveloperTestResult(ContractModel):
    request_id: str = Field(min_length=1)
    valid: bool
    scenario: str = Field(min_length=1)
    expected_digest: str = Field(min_length=1)
    actual_digest: str = Field(min_length=1)
    diagnostics: list[Diagnostic] = Field(default_factory=list)


class AuthorDeveloperResult(ContractModel):
    request_id: str = Field(min_length=1)
    valid: bool
    author_id: str | None = None
    version: str | None = None
    manifest_version: int | None = Field(default=None, ge=1)
    language: str | None = None
    language_extensions: list[str] = Field(default_factory=list)
    author_ecosystem: str | None = None
    author_package: str | None = None
    author_version_range: str | None = None
    compiler_ecosystem: str | None = None
    compiler_package: str | None = None
    compiler_version: str | None = None
    compiler_executable: str | None = None
    compiler_author_compatibility: str | None = None
    authoring_protocol_versions: list[str] = Field(default_factory=list)
    runtime_ir_versions: list[str] = Field(default_factory=list)
    execution_transport: str | None = None
    execution_framing: str | None = None
    project_runtime_required: bool | None = None
    project_runtime_discovery: str | None = None
    streaming: bool | None = None
    batching: bool | None = None
    source_locations: bool | None = None
    diagnostics: list[Diagnostic] = Field(default_factory=list)


DeveloperArtifactKind = Literal["pack", "author"]
