from __future__ import annotations

from dryv.engine.contracts.generation.context.common import (
    ContextModel,
    NameContext,
    NoteContext,
    SemanticId,
    SemanticLinkContext,
)


class HttpScopeFacetContext(ContextModel):
    root: str | None


class StructuralFacetsContext(ContextModel):
    http: HttpScopeFacetContext


class ThemeTokenContext(ContextModel):
    name: str
    kind: str
    value_json: str
    hex: str | None  # colour tokens: the sRGB `#RRGGBB[AA]` form of any notation
    argb: str | None  # colour tokens: the same colour as `0xAARRGGBB`, ready for Dart and Android


class ThemeRoleContext(ContextModel):
    role: str
    token: ThemeTokenContext


class ThemeModeContext(ContextModel):
    name: str
    color_scheme: str | None
    contrast: str | None
    density: str | None
    roles: list[ThemeRoleContext]


class ThemeContext(ContextModel):
    id: SemanticId
    name: NameContext
    description: str | None
    tokens: list[ThemeTokenContext]
    roles: list[ThemeRoleContext]
    modes: list[ThemeModeContext]


class ApplicationDestinationContext(ContextModel):
    name: NameContext
    view: SemanticLinkContext
    presentation: str | None


class ApplicationTransitionContext(ContextModel):
    name: NameContext
    source: NameContext
    target: NameContext
    operation: SemanticLinkContext | None
    kind: str


class ApplicationConnectionContext(ContextModel):
    application: SemanticLinkContext
    operation: SemanticLinkContext


class ApplicationRelayContext(ApplicationConnectionContext):
    policies: list[SemanticLinkContext]
    approvals: str | None = None
    expiry_seconds: int | None = None
    streams: bool = False


class ApplicationStoreContext(ContextModel):
    name: str
    read: bool
    write: bool


class ApplicationContext(ContextModel):
    stores: list[ApplicationStoreContext]
    provides: list[SemanticLinkContext]
    consumes: list[ApplicationConnectionContext]
    relays: list[ApplicationRelayContext]
    id: SemanticId
    name: NameContext
    description: str | None
    tags: list[str]
    roles: list[str]
    notes: list[NoteContext]
    group: SemanticLinkContext | None
    facets: StructuralFacetsContext
    theme: ThemeContext | None
    destinations: list[ApplicationDestinationContext]
    transitions: list[ApplicationTransitionContext]


class GroupContext(ContextModel):
    id: SemanticId
    name: NameContext
    description: str | None
    tags: list[str]
    roles: list[str]
    notes: list[NoteContext]
    parent: SemanticLinkContext | None
    extends: SemanticLinkContext | None
    lineage: list[SemanticLinkContext]
    facets: StructuralFacetsContext


class FeatureContext(ContextModel):
    module_scope: NameContext | None
    id: SemanticId
    name: NameContext
    description: str | None
    tags: list[str]
    roles: list[str]
    notes: list[NoteContext]
    extends: SemanticLinkContext | None
    lineage: list[SemanticLinkContext]
    group: SemanticLinkContext
