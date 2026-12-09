"""Real Engine/Jinja description fixture for isolated CLI PostgreSQL proofs."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from dryv.api.plugins.templates import parse_json_object
from dryv.engine.contracts.generation.migrations import (
    DatabaseObservation,
    MigrationPlanRequest,
    MigrationRenderRequest,
    MigrationVerificationInput,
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
from dryv.engine.modules.generation.migrations.planning import verify_migration
from dryv.engine.modules.generation.migrations.rendering import render_migration
from dryv.engine.modules.semantic.loading import load
from dryv.templating.jinja.rendering.analysis import analyze_snapshot, compiled_template
from dryv.templating.jinja.rendering.context import JsonObjectView
from pydantic import BaseModel, Field

ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "source/engine").is_dir()
)
PACK = ROOT / "examples/packs/postgresql"


class LocalJinja:
    async def provider(self, renderer: str) -> RendererProvider:
        return RendererProvider(name=renderer, version="0.1.0")

    async def analyze(self, request: TemplateAnalysisRequest) -> TemplateAnalysisResult:
        return analyze_snapshot(request.snapshot)

    async def render(self, request: TemplateRenderRequest) -> TemplateRenderResult:
        return TemplateRenderResult(
            request_id=request.request_id,
            identity=request.identity,
            content=compiled_template(request.snapshot).render(
                JsonObjectView(parse_json_object(request.context.root))
            ),
        )


class ProofRequest(BaseModel):
    database: str
    before: StorageSnapshot = Field(
        default_factory=lambda: StorageSnapshot(store="main")
    )
    observation: DatabaseObservation | None = None
    phase: str = "initial"


async def generate(request: ProofRequest) -> str:
    ir = load(ROOT / "source/engine/python/engine/tests/fixtures/ir/comments.ir.yaml")
    assert isinstance(ir, DryvIR)
    if request.phase == "update":
        ir.schemas["domain.Customer"] = ir.schemas["domain.Customer"].model_copy(
            update={"description": "Changed: 'quoted' \\ slash\nالعربية"}
        )
    if request.phase == "remove":
        ir.schemas["domain.Customer"] = ir.schemas["domain.Customer"].model_copy(
            update={"description": ""}
        )
    if request.phase == "clear":
        ir.stores["main"] = ir.stores["main"].model_copy(
            update={"namespace_descriptions": {}}
        )
        customer = ir.schemas["domain.Customer"]
        assert customer.facets is not None and customer.facets.storage is not None
        index = (customer.facets.storage.indexes or [])[0]
        ir.schemas["domain.Customer"] = customer.model_copy(
            update={
                "description": None,
                "facets": customer.facets.model_copy(
                    update={
                        "storage": customer.facets.storage.model_copy(
                            update={
                                "indexes": [
                                    index.model_copy(update={"description": None})
                                ]
                            }
                        )
                    }
                ),
            }
        )
        field = ir.schemas["domain.Customer"].fields["name"]
        ir.schemas["domain.Customer"].fields["name"] = field.model_copy(
            update={"description": None}
        )
        ir.properties.primitives["domain.Name"] = ir.properties.primitives[
            "domain.Name"
        ].model_copy(update={"description": None})
        owner = ir.schemas["domain.Order"].fields["customerId"]
        assert owner.relation is not None
        ir.schemas["domain.Order"].fields["customerId"] = owner.model_copy(
            update={"relation": owner.relation.model_copy(update={"description": None})}
        )
    plan = plan_migration(
        MigrationPlanRequest(
            store="main",
            before=request.before,
            target=ir,
            observation=request.observation
            or DatabaseObservation(database=request.database),
        )
    )
    assert plan.ready, plan.issues
    pack = load(PACK / "dryv.pack.yaml")
    assert isinstance(pack, DryvPack)
    result = await render_migration(
        MigrationRenderRequest(
            plan=plan,
            pack=pack,
            resources=(
                TemplateResource.create(
                    "migrations/up.sql.j2", (PACK / "migrations/up.sql.j2").read_text()
                ),
            ),
        ),
        LocalJinja(),
    )
    return result.model_dump_json()


if __name__ == "__main__":
    if sys.argv[1:] == ["--verify"]:
        result = verify_migration(
            MigrationVerificationInput.model_validate_json(sys.stdin.read())
        )
        print(result.model_dump_json())
    else:
        print(asyncio.run(generate(ProofRequest.model_validate_json(sys.stdin.read()))))
