from __future__ import annotations

from dryv.engine.contracts.generation.context.common import ContextModel, NameContext
from dryv.engine.contracts.generation.context.properties.base import PropertyContextBase
from dryv.engine.contracts.semantic.common import CanonicalValue


class EnumValueContext(ContextModel):
    name: NameContext
    value: str | int | float | bool
    # `value` as JSON text.
    value_json: str = ""
    title: str | None
    description: str | None


class EnumPropertyContext(PropertyContextBase):
    examples: list[CanonicalValue]
    ordered: bool
    values: list[EnumValueContext]
