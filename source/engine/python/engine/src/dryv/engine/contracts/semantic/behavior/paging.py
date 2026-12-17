"""How a handwritten operation pages its own list."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from dryv.engine.contracts.semantic.foundation.common import ContractModel


class OperationPaging(ContractModel):
    """How a handwritten operation pages its own list, named by the input and output fields.

    A read pages through `query.page`, `keyset` or `pages`; this declares the same shapes for an
    operation that has no read, so clients and docs know the cursor and page fields.
    """

    kind: Literal["keyset", "offset", "pages"]
    # Role (after, limit, offset, page, size) to the input field that carries it.
    inputs: dict[str, str]
    # Role (items, next, total, pages, page, size, limit, offset) to the output field.
    outputs: dict[str, str]
    default_limit: int | None = Field(default=None, gt=0)
    max_limit: int = Field(gt=0)

    @model_validator(mode="after")
    def bounded(self) -> OperationPaging:
        if self.default_limit is not None and self.default_limit > self.max_limit:
            raise ValueError("default_limit cannot exceed max_limit")
        return self
