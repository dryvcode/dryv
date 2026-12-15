from __future__ import annotations

from typing import Literal

from dryv.engine.contracts.generation.context.common import (
    ContextModel,
    OwnedSemanticContext,
    SemanticLinkContext,
)
from dryv.engine.contracts.generation.context.values import SemanticValueContext
from dryv.engine.contracts.semantic.behavior.operations import EventDelivery, EventRole


class EventListenerContext(ContextModel):
    kind: Literal["operation", "workflow"]
    target: SemanticLinkContext


class EventContext(OwnedSemanticContext):
    role: EventRole | None
    delivery: EventDelivery
    payload: SemanticValueContext | None
    listeners: list[EventListenerContext]
