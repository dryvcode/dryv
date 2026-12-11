from __future__ import annotations

from typing import Literal

from pydantic import model_validator

from dryv.engine.contracts.generation.context.common import (
    ContextModel,
    NameContext,
    NamedValueContext,
    OwnedSemanticContext,
    SemanticLinkContext,
    SemanticPathContext,
)
from dryv.engine.contracts.generation.context.values import OperationPortLinkContext
from dryv.engine.contracts.semantic.interfaces.experience import ViewRole


class ViewContextValueLinkContext(ContextModel):
    view: SemanticLinkContext
    name: NameContext
    value: SemanticLinkContext


class ContextBindingContext(ContextModel):
    path: SemanticPathContext
    source: ViewContextValueLinkContext


class OperationInputBindingContext(ContextModel):
    target: OperationPortLinkContext
    source: ViewContextValueLinkContext


class PresentSourceContext(ContextModel):
    port: OperationPortLinkContext | None
    select: list[SemanticPathContext]


class PresentPartContext(ContextModel):
    source: PresentSourceContext
    collection: Literal["list", "table"] | None
    context: list[OperationInputBindingContext]


class CollectTargetContext(ContextModel):
    port: OperationPortLinkContext | None
    collect: list[SemanticPathContext]
    context: list[ContextBindingContext]


class CollectPartContext(ContextModel):
    target: CollectTargetContext
    flow: Literal["inline", "overlay", "destination"] | None


class InvokePartContext(ContextModel):
    operation: SemanticLinkContext | None
    context: list[OperationInputBindingContext]
    emphasis: Literal["normal", "primary", "danger"] | None


class ViewPartContext(OwnedSemanticContext):
    view: SemanticLinkContext
    kind: Literal["present", "collect", "invoke"]
    present: PresentPartContext | None
    collect: CollectPartContext | None
    invoke: InvokePartContext | None

    @model_validator(mode="after")
    def validate_variant(self) -> ViewPartContext:
        branches = {
            "present": self.present,
            "collect": self.collect,
            "invoke": self.invoke,
        }
        active = [name for name, value in branches.items() if value is not None]
        if active != [self.kind]:
            raise ValueError("exactly the view-part branch matching kind must be populated")
        return self


class ViewPresentationContext(ContextModel):
    name: NameContext
    surface: SemanticLinkContext
    layout: Literal["flow", "master-detail"] | None
    peers: list[SemanticLinkContext]


class ViewContext(OwnedSemanticContext):
    role: ViewRole | None
    context: list[NamedValueContext]
    parts: list[ViewPartContext]
    presentations: list[ViewPresentationContext]
