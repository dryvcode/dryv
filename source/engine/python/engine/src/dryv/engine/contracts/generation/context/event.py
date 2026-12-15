from __future__ import annotations

from typing import Literal

from dryv.engine.contracts.generation.context.common import (
    ContextModel,
    NameContext,
    OwnedSemanticContext,
    SemanticLinkContext,
)
from dryv.engine.contracts.generation.context.operation import OperationPolicyRequirementContext
from dryv.engine.contracts.generation.context.values import SemanticValueContext
from dryv.engine.contracts.semantic.behavior.operations import EventDelivery, EventRole


class EventListenerContext(ContextModel):
    kind: Literal["operation", "workflow"]
    target: SemanticLinkContext


class LiveBindingContext(ContextModel):
    field: NameContext
    policy: SemanticLinkContext
    name: NameContext
    value: SemanticValueContext
    any_of: bool
    optional: bool
    nullable: bool


class LiveDeliveryContext(ContextModel):
    path: str
    policies: list[OperationPolicyRequirementContext]
    across: bool
    bindings: list[LiveBindingContext]


class EventContext(OwnedSemanticContext):
    role: EventRole | None
    delivery: EventDelivery
    payload: SemanticValueContext | None
    listeners: list[EventListenerContext]
    live: LiveDeliveryContext | None
