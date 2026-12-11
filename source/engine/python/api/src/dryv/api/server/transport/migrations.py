"""Migration transport delegates all schema decisions and SQL rendering to Engine."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from aiohttp import web
from dryv.engine.contracts.engine import ChangeAnalysis
from dryv.engine.contracts.generation.checkpoints import CheckpointComparisonInput
from dryv.engine.contracts.generation.migrations import (
    MigrationPlan,
    MigrationPlanningInput,
    MigrationRenderedRelease,
    MigrationRenderingInput,
    MigrationVerification,
    MigrationVerificationInput,
)
from pydantic import ValidationError


@runtime_checkable
class MigrationEnginePort(Protocol):
    async def compare_checkpoints(self, request: CheckpointComparisonInput) -> ChangeAnalysis: ...
    async def verify_migration(
        self, request: MigrationVerificationInput
    ) -> MigrationVerification: ...
    async def plan_migration(self, request: MigrationPlanningInput) -> MigrationPlan: ...
    async def render_migration(
        self, request: MigrationRenderingInput
    ) -> MigrationRenderedRelease: ...


def create_migration_routes(engine: MigrationEnginePort) -> web.RouteTableDef:
    routes = web.RouteTableDef()

    @routes.post("/v1/migrations/plan")
    async def plan(request: web.Request) -> web.Response:
        try:
            parsed = MigrationPlanningInput.model_validate_json(await request.text())
            result = await engine.plan_migration(parsed)
            return web.Response(text=result.model_dump_json(), content_type="application/json")
        except (ValidationError, ValueError) as exc:
            return web.json_response(
                {"code": "migration.invalid_plan", "message": str(exc)}, status=400
            )

    @routes.post("/v1/migrations/render")
    async def render(request: web.Request) -> web.Response:
        try:
            parsed = MigrationRenderingInput.model_validate_json(await request.text())
            result = await engine.render_migration(parsed)
            return web.Response(text=result.model_dump_json(), content_type="application/json")
        except (ValidationError, ValueError) as exc:
            return web.json_response(
                {"code": "migration.render_failed", "message": str(exc)}, status=400
            )

    @routes.post("/v1/migrations/verify")
    async def verify(request: web.Request) -> web.Response:
        try:
            parsed = MigrationVerificationInput.model_validate_json(await request.text())
            result = await engine.verify_migration(parsed)
            return web.Response(text=result.model_dump_json(), content_type="application/json")
        except (ValidationError, ValueError) as exc:
            return web.json_response(
                {"code": "migration.verification_failed", "message": str(exc)}, status=400
            )

    @routes.post("/v1/checkpoints/compare")
    async def compare(request: web.Request) -> web.Response:
        try:
            parsed = CheckpointComparisonInput.model_validate_json(await request.text())
            result = await engine.compare_checkpoints(parsed)
            return web.Response(
                text=result.model_dump_json(by_alias=True), content_type="application/json"
            )
        except (ValidationError, ValueError) as exc:
            return web.json_response(
                {"code": "checkpoint.comparison_failed", "message": str(exc)}, status=400
            )

    return routes
