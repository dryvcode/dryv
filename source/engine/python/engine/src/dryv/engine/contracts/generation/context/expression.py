from __future__ import annotations

from typing import Literal, TypeAlias

from dryv.engine.contracts.generation.context.common import (
    ContextModel,
    OwnedSemanticContext,
    SemanticLinkContext,
    SemanticPathContext,
)
from dryv.engine.contracts.generation.context.constraints import DurationContext
from dryv.engine.contracts.semantic.common import CanonicalValue

ExpressionNodeKind: TypeAlias = Literal[
    "literal",
    "context",
    "duration",
    "comparison",
    "arithmetic",
    "logical",
    "unary",
    "function",
    "reference",
]


class ExpressionNodeContext(ContextModel):
    kind: ExpressionNodeKind
    value: CanonicalValue | ExpressionNodeContext | None
    context: str | None
    path: SemanticPathContext | None
    operator: str | None
    values: list[ExpressionNodeContext]
    left: ExpressionNodeContext | None
    right: ExpressionNodeContext | None
    function: str | None
    field: str | None = None
    time_zone: str | None
    duration: DurationContext | None
    target: SemanticLinkContext | None


class ExpressionContext(OwnedSemanticContext):
    node: ExpressionNodeContext
    unknown: Literal["false", "true"] | None = None


ExpressionNodeContext.model_rebuild()
