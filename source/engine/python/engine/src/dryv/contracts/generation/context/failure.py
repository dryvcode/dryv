from __future__ import annotations

from dryv.contracts.generation.context.common import OwnedSemanticContext
from dryv.contracts.generation.context.types import TypeContext


class FailureContext(OwnedSemanticContext):
    code: str
    payload: TypeContext | None
