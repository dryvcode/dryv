from __future__ import annotations

from pydantic import Field

from dryv.engine.contracts.semantic.foundation.common import ContractModel
from dryv.engine.contracts.semantic.foundation.refs import ExpressionRef


class SchemaInvariant(ContractModel):
    """A rule over the schema's own fields that every valid value satisfies.

    The rule is a boolean expression. It reaches the schema's effective fields through the
    ``value`` context, as composite invariants do: ``{context: value, path: [quantity]}``.
    """

    name: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9]*$")
    rule: ExpressionRef
    description: str | None = None
    message: str | None = Field(default=None, min_length=1)
