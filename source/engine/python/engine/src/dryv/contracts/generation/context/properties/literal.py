from __future__ import annotations

from typing import Literal, TypeAlias

from dryv.contracts.generation.context.common import ContextModel
from dryv.contracts.generation.context.properties.base import PropertyContextBase
from dryv.contracts.semantic.common import CanonicalValue

LiteralKind: TypeAlias = Literal["string", "number", "boolean", "null"]


class LiteralValueContext(ContextModel):
    kind: LiteralKind
    value: CanonicalValue


class LiteralPropertyContext(PropertyContextBase):
    value: LiteralValueContext
