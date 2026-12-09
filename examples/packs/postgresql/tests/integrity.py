"""Real Engine/Jinja CHECK generation and reviewed evolution in disposable databases."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from dryv.api.plugins.templates import parse_json_object
from dryv.engine.contracts.generation.migrations import (
    DatabaseObservation,
    MigrationIntervention,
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
from dryv.engine.contracts.semantic.definitions.partitioning import (
    ListPartitionBound,
    PostgresPartition,
)
from dryv.engine.contracts.semantic.definitions.properties import EnumMember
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
    approve_checks: bool = False
    plan_only: bool = False


def quote(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


async def generate(request: ProofRequest) -> str:
    ir = load(ROOT / "source/engine/python/engine/tests/fixtures/ir/integrity.ir.yaml")
    assert isinstance(ir, DryvIR)
    if request.phase == "expand":
        enum = ir.properties.enums["records.Kind"]
        ir.properties.enums["records.Kind"] = enum.model_copy(
            update={
                "values": {**enum.values, "individual": EnumMember(value="individual")}
            }
        )
        schema = ir.schemas["records.Entry"]
        assert schema.facets is not None and schema.facets.storage is not None
        layout = schema.facets.storage.partitioning
        assert layout is not None
        ir.schemas["records.Entry"] = schema.model_copy(
            update={
                "facets": schema.facets.model_copy(
                    update={
                        "storage": schema.facets.storage.model_copy(
                            update={
                                "partitioning": layout.model_copy(
                                    update={
                                        "partitions": [
                                            *layout.partitions,
                                            PostgresPartition(
                                                name="kinds_individual",
                                                bound=ListPartitionBound(
                                                    values=["individual"]
                                                ),
                                            ),
                                        ]
                                    }
                                )
                            }
                        )
                    }
                )
            }
        )
    if request.phase == "clear-description":
        schema = ir.schemas["records.Entry"]
        assert schema.invariants is not None
        ir.schemas["records.Entry"] = schema.model_copy(
            update={
                "invariants": [
                    item.model_copy(update={"description": None})
                    for item in schema.invariants
                ]
            }
        )
    planning = MigrationPlanRequest(
        store="main",
        before=request.before,
        target=ir,
        observation=request.observation
        or DatabaseObservation(database=request.database),
    )
    plan = plan_migration(planning)
    if request.plan_only:
        return plan.model_dump_json()
    if request.approve_checks:
        interventions = []
        for change in plan.changes:
            if change.kind != "drop-check" or change.check is None:
                continue
            table = f"{quote(change.namespace)}.{quote(change.table)}"
            # Explicit fixture-owned intervention, independently verified after this step.
            verification = f"SELECT NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='{table.replace(chr(39), chr(39) * 2)}'::regclass AND conname='{change.check.name.replace(chr(39), chr(39) * 2)}') AS verified"
            interventions.append(
                MigrationIntervention(
                    change_id=change.id,
                    instructions="Reviewed fixture enum expansion; preserve all rows.",
                    sql=f"ALTER TABLE {table} DROP CONSTRAINT {quote(change.check.name)};",
                    verify_sql=verification,
                )
            )
        plan = plan_migration(
            planning.model_copy(update={"interventions": interventions})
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
