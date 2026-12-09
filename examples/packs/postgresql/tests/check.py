"""Run with the Jinja plugin environment and Engine source on PYTHONPATH."""

from __future__ import annotations

import asyncio
from pathlib import Path

from dryv.engine.contracts.generation.migrations import (
    DatabaseObservation,
    MigrationPlanRequest,
    MigrationRenderRequest,
    StorageSnapshot,
)
from dryv.engine.contracts.generation.packs import DryvPack
from dryv.engine.contracts.generation.templates import (
    RendererProvider,
    TemplateAnalysisRequest,
    TemplateAnalysisResult,
    TemplateRenderRequest,
    TemplateRenderResult,
    TemplateResource,
)
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.migrations import plan_migration
from dryv.engine.modules.generation.migrations.rendering import render_migration
from dryv.engine.modules.semantic.loading import load
from dryv.templating.jinja.rendering.analysis import analyze_snapshot, compiled_template


class LocalJinja:
    async def provider(self, renderer: str) -> RendererProvider:
        assert renderer == "jinja"
        return RendererProvider(name="jinja", version="0.1.0")

    async def analyze(self, request: TemplateAnalysisRequest) -> TemplateAnalysisResult:
        return analyze_snapshot(request.snapshot)

    async def render(self, request: TemplateRenderRequest) -> TemplateRenderResult:
        return TemplateRenderResult(
            request_id=request.request_id,
            identity=request.identity,
            content=compiled_template(request.snapshot).render(request.context.root),
        )


async def main() -> None:
    pack_root = Path(__file__).resolve().parents[1]
    repo = next(
        parent
        for parent in Path(__file__).resolve().parents
        if (parent / "source/engine").is_dir()
    )
    ir = load(
        repo / "source/engine/python/engine/tests/fixtures/ir/coordinated.ir.yaml"
    )
    assert isinstance(ir, DryvIR)
    pack = load(pack_root / "dryv.pack.yaml")
    assert isinstance(pack, DryvPack)
    plan = plan_migration(
        MigrationPlanRequest(
            store="main",
            before=StorageSnapshot(store="main"),
            target=ir,
            observation=DatabaseObservation(database="main"),
        )
    )
    assert plan.ready, plan.issues
    release = await render_migration(
        MigrationRenderRequest(
            plan=plan,
            pack=pack,
            resources=(
                TemplateResource.create(
                    "migrations/up.sql.j2",
                    (pack_root / "migrations/up.sql.j2").read_text(),
                ),
            ),
        ),
        LocalJinja(),
    )
    assert len(release.steps) == 3
    sql = "\n".join(step.sql for step in release.steps)
    assert 'CREATE TABLE "domain"."customers"' in sql
    assert 'FOREIGN KEY ("customerId")' in sql
    print("PostgreSQL pack: real Jinja analysis and rendering passed")


if __name__ == "__main__":
    asyncio.run(main())
