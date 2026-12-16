from __future__ import annotations

from typing import Annotated, Literal, TypeAlias

from pydantic import Field, StringConstraints

from dryv.engine.contracts.generation.packs import SelectionSubject
from dryv.engine.contracts.semantic.common import ContractModel

SemanticId: TypeAlias = Annotated[str, StringConstraints(min_length=1)]
SemanticSubjectName: TypeAlias = SelectionSubject | Literal["application", "group", "feature"]
NoteLabel: TypeAlias = Literal[
    "summary",
    "explanation",
    "note",
    "warning",
    "important",
    "advice",
    "comment",
    "example",
    "security",
    "usage",
    "implementation",
]


class ContextModel(ContractModel):
    """Base model for renderer-facing Dryv context contracts."""


class NameContext(ContextModel):
    raw: str
    local: str
    qualified: str
    camel: str
    pascal: str
    snake: str
    kebab: str
    constant: str
    title: str


class SemanticLinkContext(ContextModel):
    id: SemanticId
    subject: SemanticSubjectName
    name: NameContext


class NoteContext(ContextModel):
    kind: NoteLabel
    text: str = Field(min_length=1)


class LifecycleContext(ContextModel):
    deprecated: bool
    since: str | None
    reason: str | None
    replaced_by: SemanticLinkContext | None
    removed: bool


class SemanticPathContext(ContextModel):
    segments: list[str]
    dotted: str
    # Each segment in snake_case, dot-joined: what a relational pack renders as a column path.
    snake: str


class NamedValueContext(ContextModel):
    name: NameContext
    value: SemanticLinkContext


class GroupedSemanticContext(ContextModel):
    id: SemanticId
    name: NameContext
    description: str | None
    tags: list[str]
    roles: list[str]
    notes: list[NoteContext]
    group: SemanticLinkContext | None


class OwnedSemanticContext(GroupedSemanticContext):
    feature: SemanticLinkContext | None
