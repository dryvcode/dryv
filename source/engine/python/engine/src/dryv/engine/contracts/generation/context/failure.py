from __future__ import annotations

from dryv.engine.contracts.generation.context.common import OwnedSemanticContext
from dryv.engine.contracts.generation.context.types import TypeContext


class FailureContext(OwnedSemanticContext):
    code: str
    payload: TypeContext | None
