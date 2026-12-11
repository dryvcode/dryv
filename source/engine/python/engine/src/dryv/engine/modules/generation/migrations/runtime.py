from __future__ import annotations

from dryv.engine.contracts.engine import ChangeAnalysis
from dryv.engine.contracts.generation.checkpoints import CheckpointComparisonInput
from dryv.engine.contracts.generation.migrations import (
    MigrationPlan,
    MigrationPlanningInput,
    MigrationPlanRequest,
    MigrationRenderedRelease,
    MigrationRenderingInput,
    MigrationRenderRequest,
    MigrationVerification,
    MigrationVerificationInput,
)
from dryv.engine.modules.generation.checkpoints import compare_checkpoints
from dryv.engine.modules.generation.rendering import RendererPort

from .planning import plan_migration, verify_migration
from .rendering import render_migration


class MigrationRuntimeMixin:
    _renderer: RendererPort | None

    async def compare_checkpoints(self, request: CheckpointComparisonInput) -> ChangeAnalysis:
        return compare_checkpoints(request)

    async def plan_migration(self, request: MigrationPlanningInput) -> MigrationPlan:
        from dryv.engine.contracts.semantic import DryvIR
        from dryv.engine.modules.semantic.loading import DocumentFormat, loads

        target = loads(request.target.content, format=DocumentFormat(request.target.format))
        if not isinstance(target, DryvIR):
            raise ValueError("migration target must be canonical Runtime IR")
        return plan_migration(
            MigrationPlanRequest(
                store=request.store,
                before=request.before,
                target=target,
                observation=request.observation,
                interventions=request.interventions,
            )
        )

    async def verify_migration(self, request: MigrationVerificationInput) -> MigrationVerification:
        return verify_migration(request)

    async def render_migration(self, request: MigrationRenderingInput) -> MigrationRenderedRelease:
        if self._renderer is None:
            raise ValueError("migration rendering needs a connected Template Server")
        from dryv.engine.contracts.generation.packs import DryvPack
        from dryv.engine.modules.semantic.loading import DocumentFormat, loads

        pack = loads(request.pack_content, format=DocumentFormat(request.pack_format))
        if not isinstance(pack, DryvPack):
            raise ValueError("migration rendering requires a Dryv pack")
        return await render_migration(
            MigrationRenderRequest(plan=request.plan, pack=pack, resources=request.resources),
            self._renderer,
        )
