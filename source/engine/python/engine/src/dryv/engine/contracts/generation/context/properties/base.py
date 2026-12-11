from __future__ import annotations

from dryv.engine.contracts.generation.context.common import LifecycleContext, OwnedSemanticContext


class PropertyContextBase(OwnedSemanticContext):
    lifecycle: LifecycleContext
