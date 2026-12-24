from __future__ import annotations

from typing import Literal

from pydantic import Field, RootModel, field_validator

from dryv.engine.contracts.generation.context.common import ContextModel, SemanticLinkContext


class FileSourceContext(ContextModel):
    path: str


class FilePathContext(ContextModel):
    pack: str
    workspace: str
    directory: str
    name: str
    import_base: str | None = None
    """The import alias address of this file's destination root (for example ``#/modules/``),
    for addressing the pack's static files; null when no import alias applies."""


class FileSymbolsContext(RootModel[dict[str, str]]):
    """Exact named output symbols planned from pack YAML."""

    @field_validator("root")
    @classmethod
    def validate_symbols(cls, value: dict[str, str]) -> dict[str, str]:
        if any(not key or not symbol for key, symbol in value.items()):
            raise ValueError("file symbol names and values must not be empty")
        return dict(sorted(value.items()))


class GeneratedArtifactPathContext(ContextModel):
    directories: list[str]
    """Ordered directory components of the resolved pack path, excluding the file name."""
    parent: str
    stem: str
    pack: str
    workspace: str
    relative: str
    import_root: str | None = None
    prefixed: str | None = None


class GeneratedArtifactReferenceContext(ContextModel):
    template: str | None
    path: GeneratedArtifactPathContext
    symbol: str | None
    symbols: FileSymbolsContext
    subjects: list[SemanticLinkContext]


class GeneratedDependencyContext(GeneratedArtifactReferenceContext):
    target: SemanticLinkContext
    pack: str
    """Key of the pack that generated the dependency (e.g. ``examples.zod``)."""
    slot: str | None
    """The bound slot for a cross-pack dependency; null within one pack."""
    is_self: bool = False
    """The dependency is the current file (a self-referencing subject)."""


class GeneratedRepresentationsContext(ContextModel):
    """How the planner already represents one subject for the current file: only this
    file's own dependencies, in planner order. A slot lookup is null when no bound pack
    represents the subject; same-pack representations stay a list."""

    all: list[GeneratedDependencyContext]
    same_pack: list[GeneratedDependencyContext]
    schema_types: GeneratedDependencyContext | None
    schema_validation: GeneratedDependencyContext | None
    schema_persistence: GeneratedDependencyContext | None
    schema_examples: GeneratedDependencyContext | None
    property_enum_types: GeneratedDependencyContext | None
    property_types: GeneratedDependencyContext | None
    operation_client: GeneratedDependencyContext | None
    operation_server: GeneratedDependencyContext | None
    operation_implementation: GeneratedDependencyContext | None
    operation_usecase: GeneratedDependencyContext | None
    module_provider: GeneratedDependencyContext | None


class FileDependencyGroupsContext(ContextModel):
    """The current file's dependencies grouped by bound slot, or from its own pack."""

    same_pack: list[GeneratedDependencyContext]
    schema_types: list[GeneratedDependencyContext]
    schema_validation: list[GeneratedDependencyContext]
    schema_persistence: list[GeneratedDependencyContext]
    schema_examples: list[GeneratedDependencyContext]
    property_enum_types: list[GeneratedDependencyContext]
    property_types: list[GeneratedDependencyContext]
    operation_client: list[GeneratedDependencyContext]
    operation_server: list[GeneratedDependencyContext]
    operation_implementation: list[GeneratedDependencyContext]
    operation_usecase: list[GeneratedDependencyContext]
    module_provider: list[GeneratedDependencyContext]


class FileContext(ContextModel):
    template: str | None
    mode: Literal["rendered"]
    source: FileSourceContext
    path: FilePathContext
    symbol: str | None
    symbols: FileSymbolsContext
    dependencies: list[GeneratedDependencyContext]
    dependency_groups: FileDependencyGroupsContext = Field(
        default_factory=lambda: FileDependencyGroupsContext(
            same_pack=[],
            schema_types=[],
            schema_validation=[],
            schema_persistence=[],
            schema_examples=[],
            property_enum_types=[],
            property_types=[],
            operation_client=[],
            operation_server=[],
            operation_implementation=[],
            operation_usecase=[],
            module_provider=[],
        )
    )
    exports: list[GeneratedArtifactReferenceContext]
    name_shared: bool = False
    """Another subject of the same template has this subject's local name."""
    symbol_shared: bool = False
    """Another generated file of this pack declares the same primary symbol."""
