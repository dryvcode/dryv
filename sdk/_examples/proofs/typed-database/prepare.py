"""Compile the real TypeScript author and render Engine-planned PostgreSQL migrations.

Run with the Jinja project environment; writes only the caller's scratch proof directory.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import sys
from pathlib import Path

import yaml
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
from dryv.engine.modules.authoring.ingestion import AuthoringIngestionManager
from dryv.engine.modules.generation.migrations import plan_migration
from dryv.engine.modules.generation.migrations.rendering import render_migration
from dryv.engine.modules.semantic.loading import load
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from dryv.templating.jinja.rendering.analysis import analyze_snapshot, compiled_template

ROOT = Path(__file__).resolve().parents[4]


class LocalJinja:
    async def provider(self, renderer: str) -> RendererProvider:
        return RendererProvider(name=renderer, version="0.1.0")

    async def analyze(self, request: TemplateAnalysisRequest) -> TemplateAnalysisResult:
        return analyze_snapshot(request.snapshot)

    async def render(self, request: TemplateRenderRequest) -> TemplateRenderResult:
        return TemplateRenderResult(
            request_id=request.request_id,
            identity=request.identity,
            content=compiled_template(request.snapshot).render(request.context.root),
        )


async def main() -> None:
    destination = Path(sys.argv[1]).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    compiler = ROOT / "source/plugins/authoring/typescript/compiler"
    request = {
        "type": "compile-request",
        "session_id": "database-proof",
        "entrypoint": str(Path(__file__).with_name("contracts.ts")),
        "protocol_versions": ["dryv.authoring/v1alpha1"],
        "runtime_ir_versions": ["dryv.ir/v1alpha1"],
        "batch_size": 64,
    }
    process = await asyncio.to_thread(
        subprocess.run,
        ["bun", str(compiler / "bin/dryv-ts.ts"), "stdio"],
        cwd=ROOT,
        input=json.dumps(request) + "\n",
        capture_output=True,
        text=True,
        check=False,
    )
    if process.returncode:
        raise ValueError(process.stdout + process.stderr)
    manager = AuthoringIngestionManager()
    for frame in process.stdout.splitlines():
        if frame.strip():
            manager.ingest_frame("database-proof", "proof", frame)
    ir = manager.finalize("database-proof", "proof").document
    result = validate_runtime_ir(ir)
    if not result.valid:
        raise ValueError(result.diagnostics)
    (destination / "dryv.ir.yaml").write_text(
        yaml.safe_dump(ir.model_dump(mode="json", by_alias=True, exclude_none=True))
    )
    pack_root = ROOT / "sdk/_examples/packs/postgresql"
    pack = load(pack_root / "dryv.pack.yaml")
    assert isinstance(pack, DryvPack)
    plan = plan_migration(
        MigrationPlanRequest(
            store="main",
            before=StorageSnapshot(store="main"),
            target=ir,
            observation=DatabaseObservation(database="proof"),
        )
    )
    if not plan.ready:
        raise ValueError(plan.issues)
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
    (destination / "migration.sql").write_text(
        "\n".join(step.sql for step in release.steps)
    )
    for name in ["dryv.yaml", "runner"]:
        source = Path(__file__).with_name(name)
        if source.is_dir():
            shutil.copytree(source, destination / name, dirs_exist_ok=True)
        else:
            shutil.copy(source, destination / name)
    shutil.copytree(
        ROOT.parent / "packs/packs/unit", destination / "packs/unit", dirs_exist_ok=True
    )
    print(
        f"Prepared {len(ir.operations)} operations and {len(release.steps)} migration steps in {destination}"
    )


if __name__ == "__main__":
    asyncio.run(main())
