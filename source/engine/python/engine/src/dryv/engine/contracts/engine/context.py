"""Read-only discovery of the template context vocabulary, derived from the registries."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from dryv.engine.contracts.semantic.common import ContractModel


class ContextFieldInfo(ContractModel):
    name: str
    cardinality: Literal["one", "optional", "collection", "named-map"]
    required: bool
    ordering: Literal["none", "semantic", "canonical", "planner", "declared"]
    source: Literal["runtime-ir", "planning", "pack-configuration", "derived", "mixed"]
    provider: str
    composition: Literal["local", "borrowed", "reference"]
    targets: list[str] = Field(default_factory=list)
    """Context type keys this field leads to; empty for scalars."""


class ContextTypeInfo(ContractModel):
    key: str
    kind: str
    source: str
    provider: str
    fields: list[ContextFieldInfo] = Field(default_factory=list)
    variants: list[str] = Field(default_factory=list)
    named_map_key_policy: str | None = None


class ContextRootInfo(ContractModel):
    path: str
    kind: Literal["subject", "metadata"]
    context_type: str
    collection: bool = False
    subject: str | None = None
    availability: list[str] = Field(default_factory=list)


class ContextCatalog(ContractModel):
    version: Literal["dryv.context/v1alpha1"] = "dryv.context/v1alpha1"
    roots: list[ContextRootInfo]
    types: list[ContextTypeInfo]


class ContextPathInfo(ContractModel):
    """One canonical context path: where it starts, and what it reads."""

    path: str
    root: ContextRootInfo
    field: ContextFieldInfo | None
    """The last segment's field definition; null when the path is just a root."""
    targets: list[str] = Field(default_factory=list)
    named_map_key: bool = False
    """The last segment is a key of a named map (pack inputs or file symbols), declared by the pack."""


class ContextPathError(ContractModel):
    code: Literal[
        "context.path.empty",
        "context.root.unknown",
        "context.path.collection_invalid",
        "context.path.field_unknown",
        "context.path.named_map_key",
    ]
    path: str
    message: str


class ContextPathResult(ContractModel):
    info: ContextPathInfo | None = None
    error: ContextPathError | None = None
