"""Build isolated proof artifacts from canonical Engine contracts, never application output."""

from __future__ import annotations

import asyncio
import json
import shutil
import sys
from pathlib import Path

from dryv.engine.contracts.generation.execution import ExecutionDocument, ExecutionPlan
from dryv.engine.contracts.generation.migrations import (
    DatabaseObservation,
    MigrationPlanRequest,
    MigrationRenderRequest,
    StorageSnapshot,
)
from dryv.engine.contracts.generation.packs import DryvPack
from dryv.engine.contracts.generation.templates import TemplateResource
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.authoring.ingestion import AuthoringIngestionManager
from dryv.engine.modules.generation.execution.planning import execution_plan, plan_digest
from dryv.engine.modules.generation.migrations import plan_migration
from dryv.engine.modules.generation.migrations.rendering import render_migration
from dryv.engine.modules.generation.persistence.planning import persistence_plan
from dryv.engine.modules.semantic.loading import load
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from jinja2 import Environment, StrictUndefined
from jinja_execution import LocalJinja

ROOT = Path(__file__).absolute().parents[5]


async def prepare(output: Path) -> None:
    ir = load(Path(__file__).with_name("fixture") / "dryv.ir.yaml")
    if not isinstance(ir, DryvIR):
        raise TypeError("expected canonical Runtime IR")
    from dryv.engine.contracts.semantic.definitions.schema_storage import SchemaStorageIndex

    item = ir.schemas["Item"]
    assert item.facets is not None and item.facets.storage is not None
    ir.schemas["NullKeys"] = item.model_copy(
        update={
            "fields": {
                "id": item.fields["id"],
                "value": item.fields["value"].model_copy(update={"nullable": True}),
            },
            "facets": item.facets.model_copy(
                update={
                    "storage": item.facets.storage.model_copy(
                        update={
                            "name": "null_keys",
                            "indexes": [
                                SchemaStorageIndex(
                                    name="null_keys_value",
                                    fields=["value"],
                                    unique=True,
                                    nulls_not_distinct=True,
                                )
                            ],
                        }
                    )
                }
            ),
        }
    )
    validation = validate_runtime_ir(ir)
    if not validation.valid:
        raise ValueError("; ".join(item.message for item in validation.diagnostics))
    plan = execution_plan(ir, "Proof")
    pack_root = ROOT / "sdk/_examples/packs/postgresql"
    pack = load(pack_root / "dryv.pack.yaml")
    if not isinstance(pack, DryvPack):
        raise TypeError("expected SQL pack")
    resources = (
        TemplateResource.create(
            "migrations/up.sql.j2", (pack_root / "migrations/up.sql.j2").read_text()
        ),
    )
    sqls: dict[str, str] = {}
    for store in ["main", "control"]:
        migration = plan_migration(
            MigrationPlanRequest(
                store=store,
                before=StorageSnapshot(store=store),
                target=ir,
                observation=DatabaseObservation(database="proof"),
            )
        )
        if not migration.ready:
            raise ValueError("migration proof is blocked")
        result = await render_migration(
            MigrationRenderRequest(plan=migration, pack=pack, resources=resources),
            LocalJinja(),
        )
        sqls[store] = "\n".join(step.sql for step in result.steps)
    compiler = ROOT / "source/plugins/authoring/typescript/compiler"
    compiler_process = await asyncio.create_subprocess_exec(
        "bun",
        str(compiler / "dist/bin/dryv-ts.js"),
        "compile",
        str(compiler / "tests/fixtures/guard.ts"),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await compiler_process.communicate()
    if compiler_process.returncode != 0:
        raise ValueError(stderr.decode())
    manager = AuthoringIngestionManager()
    for frame in stdout.decode().splitlines():
        manager.ingest_frame("standalone", "guard", frame)
    guard_ir = manager.finalize("standalone", "guard").document
    guard_plan = persistence_plan(
        guard_ir, "geo.GuardArea", guard_ir.operations["geo.GuardArea"]
    )
    guard_migration = plan_migration(
        MigrationPlanRequest(
            store="main",
            before=StorageSnapshot(store="main"),
            target=guard_ir,
            observation=DatabaseObservation(database="proof"),
        )
    )
    if not guard_migration.ready:
        raise ValueError("Guard migration proof is blocked")
    guard_release = await render_migration(
        MigrationRenderRequest(plan=guard_migration, pack=pack, resources=resources),
        LocalJinja(),
    )
    sqls["guard"] = "\n".join(step.sql for step in guard_release.steps)
    output.mkdir(parents=True, exist_ok=True)
    text = (
        "export const document="
        + json.dumps(plan.model_dump_json(by_alias=True))
        + ";\nexport const digest="
        + json.dumps(plan_digest(plan))
        + ";\nexport const planSchema="
        + json.dumps(ExecutionPlan.model_json_schema(by_alias=True))
        + ";\nexport const recordSchema="
        + json.dumps(ExecutionDocument.model_json_schema(by_alias=True))
        + ";\nexport const sql="
        + json.dumps(sqls)
        + ";\n"
    )
    text += (
        "export const guardPlan="
        + guard_plan.model_dump_json(by_alias=True)
        + " satisfies import('./persistence/persistence.types').Plan;\n"
    )
    for name, operation in sorted(plan.operations.items()):
        if (
            operation.persistence is not None
            and operation.persistence.atomic is not None
        ):
            text += (
                "export const plan_"
                + name.rsplit("/", 1)[-1]
                + "="
                + operation.persistence.model_dump_json(by_alias=True)
                + " satisfies import('./persistence/persistence.types').Plan;\n"
            )
    from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery

    mongo_ir = ir.model_copy(deep=True)
    for name, query in mongo_ir.queries.items():
        if isinstance(query, TransactionQuery):
            mongo_ir.queries[name] = query.model_copy(update={"isolation": "snapshot"})
    mongo_plan = execution_plan(mongo_ir, "Proof")
    text += (
        "export const mongoDocument="
        + json.dumps(mongo_plan.model_dump_json(by_alias=True))
        + ";\nexport const mongoDigest="
        + json.dumps(plan_digest(mongo_plan))
        + ";\n"
    )
    (output / "proof.ts").write_text(text)
    execution_pack = Path(__file__).parent.parent
    shutil.copytree(
        execution_pack.parent / "mongodb/templates/{runtime}",
        output / "mongo",
        dirs_exist_ok=True,
    )
    shutil.copytree(
        execution_pack.parent / "mongodb-execution/templates/{runtime}",
        output / "mongo-execution",
        dirs_exist_ok=True,
    )
    shutil.copytree(
        execution_pack / "templates/runtime", output / "runtime", dirs_exist_ok=True
    )
    shutil.copytree(
        execution_pack.parent / "nestjs-persistence/templates/{runtime}",
        output / "persistence",
        dirs_exist_ok=True,
    )
    template = Environment(undefined=StrictUndefined).from_string(
        (execution_pack / "templates/{plan}/execution-plan.ts.j2").read_text()
    )
    rendered = template.render(
        pack={
            "execution": {
                "digest": plan_digest(plan),
                "document": plan.model_dump_json(by_alias=True),
                "schema_document": json.dumps(
                    ExecutionPlan.model_json_schema(by_alias=True)
                ),
                "record_schema_document": json.dumps(
                    ExecutionDocument.model_json_schema(by_alias=True)
                ),
            }
        }
    )
    (output / "execution-plan.ts").write_text(rendered)


if __name__ == "__main__":
    asyncio.run(prepare(Path(sys.argv[1])))
