from __future__ import annotations

from dryv.contracts.generation.context.common import LifecycleContext, OwnedSemanticContext


class PropertyContextBase(OwnedSemanticContext):
    lifecycle: LifecycleContext
