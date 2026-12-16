from __future__ import annotations

from typing import Annotated, ClassVar, Literal, TypeAlias

from pydantic import Field, field_validator, model_validator

from dryv.engine.contracts.semantic.foundation.common import (
    ContractModel,
    RoledMetadata,
    SemanticMetadata,
)
from dryv.engine.contracts.semantic.foundation.refs import (
    FeatureRef,
    GroupRef,
    OperationPortRef,
    OperationRef,
    SurfaceRef,
    ValueRef,
    ViewContextRef,
    ViewRef,
)
from dryv.engine.contracts.semantic.foundation.roles import VIEW_ROLES

SemanticPath: TypeAlias = list[str]


def _validate_paths(
    value: list[SemanticPath] | None, *, field_name: str
) -> list[SemanticPath] | None:
    if value is None:
        return None
    if not value:
        raise ValueError(f"{field_name} must be omitted when empty")
    normalized: list[SemanticPath] = []
    seen: set[tuple[str, ...]] = set()
    for path in value:
        if not path or any(not segment for segment in path):
            raise ValueError(f"{field_name} paths must contain non-empty segments")
        key = tuple(path)
        if key in seen:
            raise ValueError(f"{field_name} paths must be unique")
        seen.add(key)
        normalized.append(path)
    return normalized


class PresentSource(ContractModel):
    port: OperationPortRef
    select: list[SemanticPath] | None = None

    @field_validator("select")
    @classmethod
    def validate_select(cls, value: list[SemanticPath] | None) -> list[SemanticPath] | None:
        return _validate_paths(value, field_name="select")


class OperationInputBinding(ContractModel):
    """One Operation input field supplied by a View context value."""

    target: OperationPortRef
    source: ViewContextRef


def _validate_input_bindings(
    value: list[OperationInputBinding] | None, *, part_kind: str
) -> list[OperationInputBinding] | None:
    """Context bindings that supply an Operation's inputs: omitted when empty, inputs only, once each."""
    if value is None:
        return None
    if not value:
        raise ValueError(f"{part_kind} context bindings must be omitted when empty")
    seen: set[str | None] = set()
    for binding in value:
        if binding.target.direction != "input":
            raise ValueError(f"{part_kind} context bindings must target Operation input fields")
        if binding.target.field in seen:
            raise ValueError(f"{part_kind} input fields must be bound at most once")
        seen.add(binding.target.field)
    return value


class PresentPart(SemanticMetadata):
    kind: Literal["present"] = "present"
    description: str | None = None
    source: PresentSource
    collection: Literal["list", "table"] | None = None
    # Supplies the source Operation's inputs from View context, so a View can show what an Operation
    # returns for a value it holds (a detail View's identifier) without collecting it.
    context: list[OperationInputBinding] | None = None

    @field_validator("context")
    @classmethod
    def validate_context(
        cls, value: list[OperationInputBinding] | None
    ) -> list[OperationInputBinding] | None:
        return _validate_input_bindings(value, part_kind="present")


class CollectContextBinding(ContractModel):
    path: SemanticPath = Field(min_length=1)
    source: ViewContextRef

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: SemanticPath) -> SemanticPath:
        if any(not segment for segment in value):
            raise ValueError("context binding path segments must not be empty")
        return value


class CollectTarget(ContractModel):
    port: OperationPortRef
    collect: list[SemanticPath] | None = None
    context: list[CollectContextBinding] | None = None

    @field_validator("collect")
    @classmethod
    def validate_collect(cls, value: list[SemanticPath] | None) -> list[SemanticPath] | None:
        return _validate_paths(value, field_name="collect")

    @field_validator("context")
    @classmethod
    def validate_context(
        cls, value: list[CollectContextBinding] | None
    ) -> list[CollectContextBinding] | None:
        if value is not None and not value:
            raise ValueError("context bindings must be omitted when empty")
        if value is None:
            return None
        seen: set[tuple[str, ...]] = set()
        for binding in value:
            key = tuple(binding.path)
            if key in seen:
                raise ValueError("context binding paths must be unique")
            seen.add(key)
        return value


class CollectPart(SemanticMetadata):
    kind: Literal["collect"] = "collect"
    description: str | None = None
    target: CollectTarget
    flow: Literal["inline", "overlay", "destination"] | None = None


class InvokePart(SemanticMetadata):
    kind: Literal["invoke"] = "invoke"
    description: str | None = None
    operation: OperationRef
    emphasis: Literal["normal", "primary", "danger"] | None = None
    context: list[OperationInputBinding] | None = None

    @field_validator("context")
    @classmethod
    def validate_context(
        cls, value: list[OperationInputBinding] | None
    ) -> list[OperationInputBinding] | None:
        return _validate_input_bindings(value, part_kind="invoke")


Part: TypeAlias = Annotated[
    PresentPart | CollectPart | InvokePart,
    Field(discriminator="kind"),
]


class ViewPresentation(ContractModel):
    surface: SurfaceRef
    layout: Literal["flow", "master-detail"] | None = None
    peers: list[ViewRef] | None = None

    @model_validator(mode="after")
    def validate_layout(self) -> ViewPresentation:
        if self.layout == "master-detail" and not self.peers:
            raise ValueError("master-detail presentations require at least one peer View")
        if self.layout != "master-detail" and self.peers is not None:
            raise ValueError("presentation peers require master-detail layout")
        if self.peers is not None:
            unique = {item.ref: item for item in self.peers}
            object.__setattr__(self, "peers", [unique[ref] for ref in sorted(unique)])
        return self


ViewRole: TypeAlias = Literal["list", "detail", "form", "dashboard", "wizard", "search"]


class View(RoledMetadata):
    role_words: ClassVar[frozenset[str]] = VIEW_ROLES
    group: GroupRef
    role: ViewRole | None = None
    feature: FeatureRef | None = None
    description: str | None = None
    context: dict[str, ValueRef] = Field(default_factory=dict)
    parts: dict[str, Part] = Field(default_factory=dict)
    # Authored reading order of `parts`.
    part_order: list[str] | None = None
    presentations: dict[str, ViewPresentation] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_part_order(self) -> View:
        if self.part_order is not None and sorted(self.part_order) != sorted(self.parts):
            raise ValueError("part_order must list each part once")
        return self
