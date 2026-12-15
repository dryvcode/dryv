from __future__ import annotations

from dryv.engine.contracts.generation.context.common import (
    ContextModel,
    NamedValueContext,
    OwnedSemanticContext,
    SemanticLinkContext,
)
from dryv.engine.contracts.generation.context.values import SemanticValueContext
from dryv.engine.contracts.semantic.behavior.operations import PolicyRole


class PolicyValueEntryContext(NamedValueContext):
    resolved: SemanticValueContext


class PolicyValueContext(ContextModel):
    requires: list[PolicyValueEntryContext]
    provides: list[PolicyValueEntryContext]


class PolicyContext(OwnedSemanticContext):
    role: PolicyRole | None
    context: PolicyValueContext
    rule: SemanticLinkContext | None
    decides: SemanticLinkContext | None
    custom: bool
    includes: list[SemanticLinkContext]
