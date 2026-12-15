from __future__ import annotations

from pydantic import Field

from dryv.engine.contracts.semantic.foundation.common import ContractModel
from dryv.engine.contracts.semantic.foundation.refs import ExpressionRef, FailureRef


class SchemaUnique(ContractModel):
    """No two records share these fields, among those the condition covers."""

    fields: list[str] = Field(min_length=1)
    when: ExpressionRef | None = None
    failure: FailureRef
