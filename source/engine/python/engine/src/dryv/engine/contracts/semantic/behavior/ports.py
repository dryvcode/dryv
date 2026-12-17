from __future__ import annotations

from typing import Literal

from pydantic import Field

from dryv.engine.contracts.semantic.definitions.schemas import FieldArray
from dryv.engine.contracts.semantic.foundation.common import ContractModel
from dryv.engine.contracts.semantic.foundation.refs import ValueRef


class ValuePort(ContractModel):
    """One ordered semantic value consumed or produced by behavior."""

    name: str | None = Field(default=None, min_length=1)
    value: ValueRef
    # A caller may omit this value. Only Operation inputs read it.
    optional: Literal[True] | None = None
    # A secret such as a password or token. Only Operation inputs read it.
    sensitive: Literal[True] | None = None
    # The values arrive over time. Only Operation inputs read it.
    stream: Literal[True] | None = None
    # The value is a list. Only Operation inputs read it.
    array: FieldArray | None = None
