from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.generation.migrations import (
    DatabaseObservation,
    ForeignKeySnapshot,
    MigrationPlan,
    MigrationPlanRequest,
    MigrationVerificationInput,
    ObservedTable,
    StorageSnapshot,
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
from dryv.engine.modules.generation.migrations import plan_migration, storage_snapshot
from dryv.engine.modules.generation.migrations.partitioning import (
    apply_partitioning,
)
from dryv.engine.modules.generation.migrations.planning import verify_migration
from dryv.engine.modules.semantic.loading import DocumentFormat, loads
from dryv.engine.modules.semantic.storage_partitioning import (
    PartitionColumn,
    normalize_partitioning,
)

ROOT = Path(__file__).resolve().parents[7]


def fixture() -> DryvIR:
    value = loads(
        (ROOT / "source/engine/python/engine/tests/fixtures/ir/partitioning.ir.yaml").read_text(),
        format=DocumentFormat.YAML,
    )
    assert isinstance(value, DryvIR)
    return value


def country_layout() -> PostgresPartitioning:
    return PostgresPartitioning(
        strategy="list",
        keys=["country"],
        partitions=[
            PostgresPartition(name="entries_ke", bound=ListPartitionBound(values=["KE", "K'E"])),
            PostgresPartition(name="entries_other", bound=DefaultPartitionBound()),
        ],
    )


def with_layout(ir: DryvIR, layout: PostgresPartitioning, name: str = "records.Entry") -> DryvIR:
    ir = ir.model_copy(deep=True)
    schema = ir.schemas[name]
    assert schema.facets is not None and schema.facets.storage is not None
    ir.schemas[name] = schema.model_copy(
        update={
            "facets": schema.facets.model_copy(
                update={
                    "storage": schema.facets.storage.model_copy(update={"partitioning": layout})
                }
            )
        }
    )
    return ir


def initial(layout: PostgresPartitioning) -> MigrationPlan:
    return plan_migration(
        MigrationPlanRequest(
            store="main",
            target=with_layout(fixture(), layout),
            before=StorageSnapshot(store="main"),
            observation=DatabaseObservation(database="partition_proof"),
        )
    )


def test_country_layout_is_deterministic_and_does_not_modify_runtime_ir() -> None:
    ir = fixture()
    original = ir.model_dump_json()
    plan = initial(country_layout())
    assert plan.ready, plan.issues
    assert [item.kind for item in plan.changes] == [
        "create-table",
        "create-partition",
        "create-partition",
        "create-index",
    ]
    assert plan == initial(country_layout())
    storage_snapshot(with_layout(ir, country_layout()), "main")
    assert ir.model_dump_json() == original
    assert "partitioning" not in storage_snapshot(ir, "main").tables[0].model_dump()


def test_nested_country_time_hash_layout_orders_parents_before_children() -> None:
    hashed = PostgresPartitioning(
        strategy="hash",
        keys=["owner"],
        partitions=[
            PostgresPartition(
                name=f"entries_h{i}", bound=HashPartitionBound(modulus=2, remainder=i)
            )
            for i in range(2)
        ],
    )
    time = PostgresPartitioning(
        strategy="range",
        keys=["day"],
        partitions=[
            PostgresPartition(
                name="entries_2026",
                bound=RangePartitionBound(lower=["2026-01-01"], upper=["2027-01-01"]),
                partitioning=hashed,
            )
        ],
    )
    layout = PostgresPartitioning(
        strategy="list",
        keys=["country"],
        partitions=[
            PostgresPartition(
                name="zz_country",
                bound=ListPartitionBound(values=["KE"]),
                partitioning=time,
            )
        ],
    )
    plan = initial(layout)
    assert plan.ready, plan.issues
    parts = [item for item in plan.changes if item.partition is not None]
    assert [item.partition_depth for item in parts] == [0, 1, 2, 2]


@pytest.mark.parametrize("key", ["absent", "quantity"])
def test_missing_keys_and_primary_keys_are_rejected(key: str) -> None:
    with pytest.raises(ValueError, match=r"partition key|primary key"):
        layout = country_layout().model_copy(update={"keys": [key]})
        if key == "quantity":
            layout = layout.model_copy(
                update={
                    "partitions": [
                        PostgresPartition(name="a", bound=ListPartitionBound(values=[1]))
                    ]
                }
            )
        initial(layout)


def test_unique_keys_and_relation_names_must_remain_valid() -> None:
    snapshot = storage_snapshot(fixture(), "main")
    table = snapshot.tables[0]
    index = table.indexes[0].model_copy(update={"unique": True})
    bad = snapshot.model_copy(update={"tables": [table.model_copy(update={"indexes": [index]})]})
    with pytest.raises(ValueError, match="unique index"):
        apply_partitioning(bad, {"records.Entry": country_layout()})
    collision = PostgresPartitioning(
        strategy="list",
        keys=["country"],
        partitions=[PostgresPartition(name="entries", bound=ListPartitionBound(values=["KE"]))],
    )
    with pytest.raises(ValueError, match="conflicts"):
        initial(collision)
    with pytest.raises(ValueError, match="wrong-store"):
        apply_partitioning(snapshot, {"elsewhere.Entry": country_layout()})


def test_overlapping_or_malformed_bounds_are_rejected() -> None:
    with pytest.raises(ValidationError, match="overlap"):
        PostgresPartitioning(
            strategy="list",
            keys=["country"],
            partitions=[
                PostgresPartition(name="a", bound=ListPartitionBound(values=["KE"])),
                PostgresPartition(name="b", bound=ListPartitionBound(values=["KE"])),
            ],
        )
    with pytest.raises(ValidationError, match="less than"):
        HashPartitionBound(modulus=2, remainder=2)
    with pytest.raises(ValidationError, match="default"):
        PostgresPartitioning(
            strategy="hash",
            keys=["owner"],
            partitions=[PostgresPartition(name="a", bound=DefaultPartitionBound())],
        )
    with pytest.raises(ValueError, match="overlap"):
        initial(
            PostgresPartitioning(
                strategy="range",
                keys=["day"],
                partitions=[
                    PostgresPartition(
                        name="a",
                        bound=RangePartitionBound(lower=["2026-01-01"], upper=["2026-07-01"]),
                    ),
                    PostgresPartition(
                        name="b",
                        bound=RangePartitionBound(lower=["2026-06-01"], upper=["2027-01-01"]),
                    ),
                ],
            )
        )


def test_default_partition_additions_and_layout_changes_require_interventions() -> None:
    before = initial(country_layout()).after
    observed = DatabaseObservation(
        database="partition_proof",
        tables=[
            ObservedTable.model_validate(
                {
                    **before.tables[0].model_dump(exclude={"schema_ref"}),
                    "has_rows": True,
                }
            )
        ],
    )
    extra = PostgresPartition(name="entries_ug", bound=ListPartitionBound(values=["UG"]))
    layout = country_layout().model_copy(
        update={"partitions": [*country_layout().partitions, extra]}
    )
    request = MigrationPlanRequest(
        store="main",
        target=with_layout(fixture(), layout),
        before=before,
        observation=observed,
    )
    addition = plan_migration(request)
    assert not addition.ready
    assert addition.changes[0].intervention_required
    assert "default" in (addition.changes[0].reason or "")
    removal = plan_migration(request.model_copy(update={"target": fixture()}))
    assert not removal.ready
    assert removal.changes[0].kind == "change-partitioning"
    safe = plan_migration(
        request.model_copy(
            update={
                "observation": observed.model_copy(
                    update={"tables": [observed.tables[0].model_copy(update={"has_rows": False})]}
                )
            }
        )
    )
    assert safe.ready, safe.issues


def test_partition_drift_is_checked_and_numeric_values_are_canonicalized() -> None:
    expected = initial(country_layout()).after
    observed = ObservedTable.model_validate(expected.tables[0].model_dump(exclude={"schema_ref"}))
    request = MigrationVerificationInput(
        expected=expected, observation=DatabaseObservation(database="proof", tables=[observed])
    )
    assert verify_migration(request).matches
    assert not verify_migration(
        request.model_copy(
            update={
                "observation": request.observation.model_copy(
                    update={"tables": [observed.model_copy(update={"partitioning": None})]}
                )
            }
        )
    ).matches
    layout = PostgresPartitioning(
        strategy="list",
        keys=["quantity"],
        partitions=[PostgresPartition(name="a", bound=ListPartitionBound(values=[1, "1.0"]))],
    )
    with pytest.raises(ValueError, match="overlap"):
        initial(layout)


def test_store_layouts_are_projected_to_packs_and_unsupported_packs_fail() -> None:
    from dryv.engine.contracts.engine import TextFile
    from dryv.engine.contracts.generation.templates import (
        ContextRequirementSet,
        ExactContextRequirement,
    )
    from dryv.engine.modules.generation.context.projection import DemandDrivenContextProjector
    from dryv.engine.modules.generation.planning import plan_project
    from dryv.engine.modules.generation.templates.paths import (
        InvocationEnvelope,
        validate_requirements,
    )
    from tests.modules.generation.planning.support import project_from_documents

    manifest = """version: dryv.pack/v1alpha1
key: demo
source: templates
info: {title: Layout projection, version: "1"}
capabilities: {persistence: true, stores: true, partitioning: true}
selections:
  entities: {subject: schema, scope: each, filter: {all: {role: entity}}}
templates:
  entry: {$ref: '#/selections/entities'}
"""
    project = project_from_documents(
        ir=with_layout(
            fixture(),
            PostgresPartitioning(
                strategy="list",
                keys=["country"],
                partitions=[
                    PostgresPartition(name="entries_ke", bound=ListPartitionBound(values=["KE"]))
                ],
            ),
        ).model_dump_json(by_alias=True, exclude_none=True),
        manifests={"demo": manifest},
        resources=(
            TextFile(
                path="packs/demo/templates/{entry}/$(subject.name.kebab).sql", content="layout"
            ),
        ),
    )
    usage = next(
        file
        for file in project.workspace.files
        if isinstance(file, TextFile) and file.path == "dryv.yaml"
    )
    content = usage.content.replace(
        "    destination:", "    store: {$ref: '#/stores/main'}\n    destination:"
    )
    content += """
stores:
  main:
    database: proof
    admin_env: ADMIN_URL
    runtime_env: RUNTIME_URL
"""
    files = [
        file.model_copy(update={"content": content}) if file is usage else file
        for file in project.workspace.files
    ]
    project = project.model_copy(
        update={"workspace": project.workspace.model_copy(update={"files": files})}
    )
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    artifact = plan.artifacts[0]
    requirements = validate_requirements(
        ContextRequirementSet(
            exact=(
                ExactContextRequirement(path="pack.connection.partitioning[].keys[].snake"),
                ExactContextRequirement(
                    path="pack.connection.partitioning[].partitions[].bound.values[].text"
                ),
            )
        ),
        InvocationEnvelope(subject="schema", scope="each"),
    )
    projected = DemandDrivenContextProjector().project(project, plan, artifact, requirements)
    assert projected.root == {
        "pack": {
            "connection": {
                "partitioning": [
                    {
                        "keys": [{"snake": "country"}],
                        "partitions": [{"bound": {"values": [{"text": "KE"}]}}],
                    },
                ]
            }
        }
    }
    unsupported = [
        file.model_copy(
            update={"content": manifest.replace("partitioning: true", "partitioning: false")}
        )
        if isinstance(file, TextFile) and file.path.endswith("dryv.pack.yaml")
        else file
        for file in files
    ]
    refused = plan_project(
        project.model_copy(
            update={"workspace": project.workspace.model_copy(update={"files": unsupported})}
        )
    )
    assert not refused.success
    assert any(item.code == "pack.partitioning.unsupported" for item in refused.diagnostics)


def test_foreign_keys_must_include_partition_routes() -> None:
    snapshot = storage_snapshot(fixture(), "main")
    table = snapshot.tables[0]
    source = table.model_copy(
        update={
            "schema_ref": "#/schemas/records.Child",
            "name": "children",
            "indexes": [],
            "foreign_keys": [
                ForeignKeySnapshot(
                    name="child_entry",
                    columns=["id"],
                    target_namespace="records",
                    target_table="entries",
                    target_columns=["id"],
                )
            ],
        }
    )
    with pytest.raises(ValueError, match="foreign key"):
        apply_partitioning(
            snapshot.model_copy(update={"tables": [table, source]}),
            {"records.Entry": country_layout()},
        )


def test_numeric_and_timestamp_bounds_preserve_precision_and_normalize_timezones() -> None:
    precise = "123456789012345678901234567890.123456789"
    numeric = PostgresPartitioning(
        strategy="list",
        keys=["amount"],
        partitions=[PostgresPartition(name="exact", bound=ListPartitionBound(values=[precise]))],
    )
    result = normalize_partitioning(numeric, [PartitionColumn(name="amount", type="numeric")])
    assert isinstance(result.partitions[0].bound, ListPartitionBound)
    assert result.partitions[0].bound.values == [precise]
    times = PostgresPartitioning(
        strategy="range",
        keys=["at"],
        partitions=[
            PostgresPartition(
                name="day",
                bound=RangePartitionBound(
                    lower=["2026-11-20T03:00:00+03:00"], upper=["2026-11-21T00:00:00Z"]
                ),
            )
        ],
    )
    normalized = normalize_partitioning(times, [PartitionColumn(name="at", type="timestamptz")])
    assert isinstance(normalized.partitions[0].bound, RangePartitionBound)
    assert normalized.partitions[0].bound.lower == ["2026-11-20 00:00:00+00:00"]
    with pytest.raises(ValueError, match="timezone"):
        normalize_partitioning(times, [PartitionColumn(name="at", type="timestamp")])


def test_schema_facet_series_is_deterministic_and_additive() -> None:
    layout = PostgresPartitioning(
        strategy="range",
        keys=["day"],
        series=RangePartitionSeries(
            start="2026-01-01", end="2026-04-01", unit="month", name="captures_{year}_{month}"
        ),
    )
    ir = with_layout(fixture(), layout)
    before = storage_snapshot(ir, "main")
    tree = before.tables[0].partitioning
    assert tree is not None and tree.series is None
    assert [item.name for item in tree.partitions] == [
        "captures_2026_01",
        "captures_2026_02",
        "captures_2026_03",
    ]
    assert tree.partitions[1].bound == RangePartitionBound(
        lower=["2026-02-01"], upper=["2026-03-01"]
    )
    assert layout.series is not None
    extended = layout.model_copy(
        update={"series": layout.series.model_copy(update={"end": "2026-05-01"})}
    )
    observation = DatabaseObservation(
        database="proof",
        tables=[ObservedTable.model_validate(before.tables[0].model_dump(exclude={"schema_ref"}))],
    )
    plan = plan_migration(
        MigrationPlanRequest(
            store="main",
            before=before,
            target=with_layout(fixture(), extended),
            observation=observation,
        )
    )
    assert plan.ready, plan.issues
    assert len(plan.changes) == 1 and plan.changes[0].kind == "create-partition"
    assert (
        plan.changes[0].partition is not None
        and plan.changes[0].partition.name == "captures_2026_04"
    )


def test_composite_ranges_use_lexicographic_bounds_and_reject_arity_or_overlap() -> None:
    columns = [PartitionColumn("year", "integer"), PartitionColumn("month", "integer")]
    layout = PostgresPartitioning(
        strategy="range",
        keys=["year", "month"],
        partitions=[
            PostgresPartition(
                name="half", bound=RangePartitionBound(lower=[2026, 1], upper=[2026, 7])
            ),
            PostgresPartition(
                name="later", bound=RangePartitionBound(lower=[2026, 7], upper=[2027, 1])
            ),
        ],
    )
    normalized = normalize_partitioning(layout, columns)
    assert normalized.partitions[0].bound == RangePartitionBound(
        lower=["2026", "1"], upper=["2026", "7"]
    )
    with pytest.raises(ValidationError, match="arity"):
        PostgresPartitioning(
            strategy="range",
            keys=["year", "month"],
            partitions=[
                PostgresPartition(name="bad", bound=RangePartitionBound(lower=[2026], upper=[2027]))
            ],
        )
    with pytest.raises(ValidationError, match="exactly one"):
        PostgresPartitioning(
            strategy="list",
            keys=["year", "month"],
            partitions=[PostgresPartition(name="bad", bound=ListPartitionBound(values=[2026]))],
        )
    with pytest.raises(ValueError, match="overlap"):
        normalize_partitioning(
            layout.model_copy(
                update={
                    "partitions": [
                        layout.partitions[0],
                        PostgresPartition(
                            name="collision",
                            bound=RangePartitionBound(lower=[2026, 6], upper=[2026, 8]),
                        ),
                    ]
                }
            ),
            columns,
        )


def test_hash_mixed_moduli_are_validated_by_divisibility_and_overlap() -> None:
    layout = PostgresPartitioning(
        strategy="hash",
        keys=["country", "owner"],
        partitions=[
            PostgresPartition(name="even", bound=HashPartitionBound(modulus=2, remainder=0)),
            PostgresPartition(name="odd_one", bound=HashPartitionBound(modulus=4, remainder=1)),
            PostgresPartition(name="odd_three", bound=HashPartitionBound(modulus=4, remainder=3)),
        ],
    )
    assert normalize_partitioning(
        layout, [PartitionColumn("country", "text"), PartitionColumn("owner", "text")]
    ).keys == ["country", "owner"]
    with pytest.raises(ValidationError, match="overlap"):
        PostgresPartitioning(
            strategy="hash",
            keys=["owner"],
            partitions=[
                PostgresPartition(name="even", bound=HashPartitionBound(modulus=2, remainder=0)),
                PostgresPartition(
                    name="also_even", bound=HashPartitionBound(modulus=4, remainder=2)
                ),
            ],
        )


def test_invalid_series_names_intervals_and_global_collisions_fail_early() -> None:
    with pytest.raises(ValidationError, match="placeholders"):
        RangePartitionSeries(
            start="2026-01-01", end="2027-01-01", unit="month", name="{year.__class__}"
        )
    for start, end in [("2026-01-02", "2026-04-01"), ("2026-01-01", "2026-03-15")]:
        with pytest.raises(ValueError, match=r"first day|align"):
            initial(
                PostgresPartitioning(
                    strategy="range",
                    keys=["day"],
                    series=RangePartitionSeries(
                        start=start, end=end, unit="month", name="month_{year}_{month}"
                    ),
                )
            )
    with pytest.raises(ValueError, match="unique"):
        initial(
            PostgresPartitioning(
                strategy="range",
                keys=["day"],
                series=RangePartitionSeries(
                    start="2026-01-01", end="2026-03-01", unit="month", name="constant"
                ),
            )
        )


def test_composite_reference_preserves_partition_routes_and_lifecycle_without_weaker_scalar_fk() -> (
    None
):
    from dryv.engine.contracts.semantic.definitions.schemas import Relation, SchemaStorageConstraint
    from dryv.engine.contracts.semantic.foundation.refs import SchemaFieldRef, SchemaRef

    ir = with_layout(fixture(), country_layout())
    parent = ir.schemas["records.Entry"]
    assert parent.facets is not None and parent.facets.storage is not None
    fields = dict(parent.fields)
    fields["parentId"] = fields["id"].model_copy(
        update={
            "mutation": None,
            "relation": Relation(
                target=SchemaFieldRef(ref="#/schemas/records.Entry", field="id"),
                cardinality="many-to-one",
                on_delete="cascade",
            ),
        }
    )
    child = parent.model_copy(
        update={
            "fields": fields,
            "facets": parent.facets.model_copy(
                update={
                    "storage": parent.facets.storage.model_copy(
                        update={
                            "name": "children",
                            "partitioning": None,
                            "indexes": None,
                            "constraints": [
                                SchemaStorageConstraint(
                                    name="SameCountry",
                                    kind="references",
                                    fields=["parentId", "country"],
                                    target=SchemaRef(ref="#/schemas/records.Entry"),
                                    target_fields=["id", "country"],
                                )
                            ],
                        }
                    )
                }
            ),
        }
    )
    ir.schemas["records.Child"] = child
    snapshot = storage_snapshot(ir, "main")
    source = next(table for table in snapshot.tables if table.name == "children")
    assert len(source.foreign_keys) == 1
    assert source.foreign_keys[0].target_columns == ["id", "country"]
    assert source.foreign_keys[0].on_delete == "cascade"
    fields["country"] = fields["country"].model_copy(update={"nullable": True})
    ir.schemas["records.Child"] = child.model_copy(update={"fields": fields})
    with pytest.raises(ValueError, match="non_unique_target"):
        storage_snapshot(ir, "main")


def test_empty_default_partition_evidence_allows_additive_routes_without_relocation() -> None:
    before = initial(country_layout()).after
    layout = country_layout().model_copy(
        update={
            "partitions": [
                *country_layout().partitions,
                PostgresPartition(name="entries_ug", bound=ListPartitionBound(values=["UG"])),
            ]
        }
    )
    live = ObservedTable.model_validate(
        {
            **before.tables[0].model_dump(exclude={"schema_ref"}),
            "has_rows": True,
            "partition_rows": {"entries_other": False},
        }
    )
    plan = plan_migration(
        MigrationPlanRequest(
            store="main",
            before=before,
            target=with_layout(fixture(), layout),
            observation=DatabaseObservation(database="proof", tables=[live]),
        )
    )
    assert plan.ready, plan.issues
    assert len(plan.changes) == 1 and not plan.changes[0].intervention_required
    occupied = live.model_copy(update={"partition_rows": {"entries_other": True}})
    blocked = plan_migration(
        MigrationPlanRequest(
            store="main",
            before=before,
            target=with_layout(fixture(), layout),
            observation=DatabaseObservation(database="proof", tables=[occupied]),
        )
    )
    assert not blocked.ready and blocked.changes[0].intervention_required
