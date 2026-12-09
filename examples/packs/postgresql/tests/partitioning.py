"""Real Engine/Jinja fixture used by the CLI's isolated PostgreSQL partition proof."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from dryv.api.plugins.templates import parse_json_object
from dryv.engine.contracts.generation.migrations import (
    DatabaseObservation,
    MigrationPlanRequest,
    MigrationRenderedRelease,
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
    DefaultPartitionBound,
    HashPartitionBound,
    ListPartitionBound,
    PostgresPartition,
    PostgresPartitioning,
    RangePartitionBound,
    RangePartitionSeries,
)
from dryv.engine.contracts.semantic.definitions.schemas import (
    Relation,
    SchemaStorageConstraint,
)
from dryv.engine.contracts.semantic.foundation.refs import SchemaFieldRef, SchemaRef
from dryv.engine.modules.generation.migrations import plan_migration
from dryv.engine.modules.generation.migrations.planning import verify_migration
from dryv.engine.modules.generation.migrations.rendering import render_migration
from dryv.engine.modules.semantic.loading import load
from dryv.templating.jinja.rendering.analysis import analyze_snapshot, compiled_template
from dryv.templating.jinja.rendering.context import JsonObjectView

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


def layouts() -> dict[str, PostgresPartitioning]:
    country = PostgresPartitioning(
        strategy="list",
        keys=["country"],
        partitions=[
            PostgresPartition(
                name="country_ke",
                bound=ListPartitionBound(
                    values=["KE", "K'E", r"K\E", "X'); DROP TABLE records.country; --"]
                ),
            ),
            PostgresPartition(name="country_other", bound=DefaultPartitionBound()),
        ],
    )
    language = PostgresPartitioning(
        strategy="list",
        keys=["language"],
        partitions=[
            PostgresPartition(
                name="language_en", bound=ListPartitionBound(values=["en"])
            ),
            PostgresPartition(name="language_other", bound=DefaultPartitionBound()),
        ],
    )
    owners = PostgresPartitioning(
        strategy="hash",
        keys=["owner"],
        partitions=[
            PostgresPartition(
                name=f"owners_h{i}", bound=HashPartitionBound(modulus=2, remainder=i)
            )
            for i in range(2)
        ],
    )
    visits = PostgresPartitioning(
        strategy="range",
        keys=["day"],
        partitions=[
            PostgresPartition(
                name="visits_2026",
                bound=RangePartitionBound(lower=["2026-01-01"], upper=["2027-01-01"]),
            ),
            PostgresPartition(name="visits_other", bound=DefaultPartitionBound()),
        ],
    )
    nested = PostgresPartitioning(
        strategy="list",
        keys=["country"],
        partitions=[
            PostgresPartition(
                name="nested_ke",
                bound=ListPartitionBound(values=["KE"]),
                partitioning=PostgresPartitioning(
                    strategy="range",
                    keys=["day"],
                    partitions=[
                        PostgresPartition(
                            name="nested_2026",
                            bound=RangePartitionBound(
                                lower=["2026-01-01"], upper=["2027-01-01"]
                            ),
                        ),
                        PostgresPartition(
                            name="nested_other", bound=DefaultPartitionBound()
                        ),
                    ],
                ),
            )
        ],
    )
    return {
        f"records.{name}": layout
        for name, layout in [
            ("Country", country),
            ("Language", language),
            ("Owners", owners),
            ("Visits", visits),
            ("Nested", nested),
            (
                "Composite",
                PostgresPartitioning(
                    strategy="range",
                    keys=["quantity", "day"],
                    partitions=[
                        PostgresPartition(
                            name="composite_2026",
                            bound=RangePartitionBound(
                                lower=[1, "2026-01-01"], upper=[2, "2026-01-01"]
                            ),
                        )
                    ],
                ),
            ),
            (
                "Calendar",
                PostgresPartitioning(
                    strategy="range",
                    keys=["day"],
                    series=RangePartitionSeries(
                        start="2026-01-01",
                        end="2026-04-01",
                        unit="month",
                        name="calendar_{year}_{month}",
                    ),
                ),
            ),
            (
                "Mixed",
                PostgresPartitioning(
                    strategy="hash",
                    keys=["owner", "country"],
                    partitions=[
                        PostgresPartition(
                            name="mixed_even",
                            bound=HashPartitionBound(modulus=2, remainder=0),
                        ),
                        PostgresPartition(
                            name="mixed_one",
                            bound=HashPartitionBound(modulus=4, remainder=1),
                        ),
                        PostgresPartition(
                            name="mixed_three",
                            bound=HashPartitionBound(modulus=4, remainder=3),
                        ),
                    ],
                ),
            ),
        ]
    }


async def generate(
    database: str,
    before: StorageSnapshot | None = None,
    observation: DatabaseObservation | None = None,
) -> MigrationRenderedRelease:
    ir = load(
        ROOT / "source/engine/python/engine/tests/fixtures/ir/partitioning.ir.yaml"
    )
    assert isinstance(ir, DryvIR)
    source = ir.schemas.pop("records.Entry")
    assert source.facets is not None and source.facets.storage is not None
    policies = layouts()
    if before is not None:
        calendar = policies["records.Calendar"]
        assert calendar.series is not None
        policies["records.Calendar"] = calendar.model_copy(
            update={"series": calendar.series.model_copy(update={"end": "2026-05-01"})}
        )
    for name in policies:
        table_name = name.split(".")[1].lower()
        storage = source.facets.storage.model_copy(
            update={
                "name": table_name,
                "partitioning": policies[name],
                "primary_key": [*(source.facets.storage.primary_key or []), "quantity"]
                if table_name == "composite"
                else source.facets.storage.primary_key,
                "indexes": [
                    index.model_copy(update={"name": f"{table_name}_owner"})
                    for index in source.facets.storage.indexes or []
                ],
            }
        )
        ir.schemas[name] = source.model_copy(
            update={"facets": source.facets.model_copy(update={"storage": storage})}
        )
    fields = dict(source.fields)
    fields["parentId"] = fields["id"].model_copy(
        update={
            "mutation": None,
            "relation": Relation(
                target=SchemaFieldRef(ref="#/schemas/records.Country", field="id"),
                cardinality="many-to-one",
            ),
        }
    )
    child_storage = source.facets.storage.model_copy(
        update={
            "name": "children",
            "indexes": None,
            "partitioning": None,
            "constraints": [
                SchemaStorageConstraint(
                    name="SameCountry",
                    kind="references",
                    fields=["parentId", "country"],
                    target=SchemaRef(ref="#/schemas/records.Country"),
                    target_fields=["id", "country"],
                )
            ],
        }
    )
    ir.schemas["records.Child"] = source.model_copy(
        update={
            "fields": fields,
            "facets": source.facets.model_copy(update={"storage": child_storage}),
        }
    )
    pack = load(PACK / "dryv.pack.yaml")
    assert isinstance(pack, DryvPack)
    plan = plan_migration(
        MigrationPlanRequest(
            store="main",
            before=before or StorageSnapshot(store="main"),
            target=ir,
            observation=observation or DatabaseObservation(database=database),
        )
    )
    assert plan.ready, plan.issues
    return await render_migration(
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


if __name__ == "__main__":
    if sys.argv[1:] == ["--verify"]:
        result = verify_migration(
            MigrationVerificationInput.model_validate_json(sys.stdin.read())
        )
        print(result.model_dump_json())
        sys.exit(0 if result.matches else 1)
    if sys.argv[1:] == ["--extend"]:
        request = MigrationVerificationInput.model_validate_json(sys.stdin.read())
        release = asyncio.run(
            generate(
                request.observation.database, request.expected, request.observation
            )
        )
    else:
        release = asyncio.run(generate(sys.argv[1] if len(sys.argv) > 1 else "proof"))
    print(release.model_dump_json())
