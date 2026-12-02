from __future__ import annotations

from typing import Literal

from dryv.contracts.generation.context.common import (
    ContextModel,
    OwnedSemanticContext,
    SemanticLinkContext,
)
from dryv.contracts.generation.context.values import SemanticValueContext
from dryv.contracts.semantic.behavior.operations import EventRole


class EventListenerContext(ContextModel):
    kind: Literal["operation", "workflow"]
    target: SemanticLinkContext


class EventContext(OwnedSemanticContext):
    role: EventRole | None
    payload: SemanticValueContext | None
    listeners: list[EventListenerContext]
