from __future__ import annotations

from typing import TYPE_CHECKING

from dryv.engine.contracts.generation.context.common import ContextModel, NameContext
from dryv.engine.contracts.generation.context.constraints import ArrayBoundsContext
from dryv.engine.contracts.generation.context.expression import ExpressionContext
from dryv.engine.contracts.generation.context.properties.base import PropertyContextBase
from dryv.engine.contracts.semantic.common import CanonicalValue

if TYPE_CHECKING:
    from dryv.engine.contracts.generation.context.values import SemanticValueContext


class CompositeFieldContext(ContextModel):
    name: NameContext
    value: SemanticValueContext
    optional: bool
    nullable: bool
    array: ArrayBoundsContext | None
    tags: list[str]


class CompositePropertyContext(PropertyContextBase):
    examples: list[CanonicalValue]
    fields: list[CompositeFieldContext]
    invariants: list[ExpressionContext]
