from pathlib import Path

from dryv.engine.contracts.generation.migrations import (
    DatabaseObservation,
    MigrationPlanRequest,
    MigrationVerificationInput,
    ObservedTable,
    StorageSnapshot,
)
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.migrations import plan_migration, storage_snapshot
from dryv.engine.modules.generation.migrations.planning import verify_migration
from dryv.engine.modules.semantic.loading import DocumentFormat, loads
from tests.modules.semantic.validation.test_stores import fixture


def test_initial_and_additive_plans_are_deterministic_and_no_soft_reference_becomes_fk() -> None:
    ir = fixture()
    request = MigrationPlanRequest(
        store="main",
        before=StorageSnapshot(store="main"),
        target=ir,
        observation=DatabaseObservation(database="main"),
    )
    plan = plan_migration(request)
    assert plan.ready, plan.issues
    assert [change.kind for change in plan.changes] == [
        "create-table",
        "create-table",
        "add-foreign-key",
    ]
    assert plan == plan_migration(request)
    operational = storage_snapshot(ir, "operations")
    assert not operational.tables[0].foreign_keys


def test_required_column_with_existing_rows_requires_explicit_backfill() -> None:
    ir = fixture()
    after = storage_snapshot(ir, "main")
    old_tables = [
        table.model_copy(
            update={"columns": [column for column in table.columns if column.name != "name"]}
        )
        for table in after.tables
    ]
    before = after.model_copy(update={"tables": old_tables})
    observed = [
        ObservedTable.model_validate({**table.model_dump(exclude={"schema_ref"}), "has_rows": True})
        for table in before.tables
    ]
    plan = plan_migration(
        MigrationPlanRequest(
            store="main",
            before=before,
            target=ir,
            observation=DatabaseObservation(database="main", tables=observed),
        )
    )
    assert not plan.ready
    assert len(plan.changes) == 1
    assert plan.changes[0].kind == "add-column"
    assert plan.changes[0].intervention_required
    assert "backfill" in (plan.changes[0].reason or "")


def test_unexplained_live_drift_blocks_a_plan_even_when_contracts_are_unchanged() -> None:
    ir = fixture()
    before = storage_snapshot(ir, "main")
    plan = plan_migration(
        MigrationPlanRequest(
            store="main", before=before, target=ir, observation=DatabaseObservation(database="main")
        )
    )
    assert not plan.ready
    assert any("drift" in issue for issue in plan.issues)


def test_spatial_snapshot_orders_extension_table_indexes_and_view() -> None:
    root = Path(__file__).resolve().parents[7]
    loaded = loads(
        (root / "source/engine/python/engine/tests/fixtures/ir/geography.ir.yaml").read_text(),
        format=DocumentFormat.YAML,
    )
    assert isinstance(loaded, DryvIR)
    observation = DatabaseObservation(database="main")
    plan = plan_migration(
        MigrationPlanRequest(
            store="main",
            before=StorageSnapshot(store="main"),
            target=loaded,
            observation=observation,
        )
    )
    assert plan.ready, plan.issues
    assert [change.kind for change in plan.changes] == [
        "create-extension",
        "create-table",
        "create-index",
        "create-index",
        "create-view",
    ]
    assert [item.method for item in plan.after.tables[0].indexes] == [None, "gist"]
    predicate = plan.after.tables[0].indexes[0].where
    assert predicate is not None and predicate.field == "validUntil" and predicate.is_null
    assert plan.after.views[0].name == "current_geometries"
    assert [column.field for column in plan.after.views[0].columns] == ["centroid", "featureId"]
    columns = {column.name: column for column in plan.after.tables[0].columns}
    assert columns["sourcePosition"].geometry is not None
    assert columns["sourcePosition"].geometry.dimensions == "xyzm"
    assert columns["area"].generated is not None
    assert columns["area"].generated.function == "area"
    observed = ObservedTable.model_validate(plan.after.tables[0].model_dump(exclude={"schema_ref"}))
    verification = verify_migration(
        MigrationVerificationInput(
            expected=plan.after,
            observation=DatabaseObservation(
                database="main",
                tables=[observed],
                views=plan.after.views,
                extensions=["postgis", "plpgsql"],
            ),
        )
    )
    assert verification.matches, verification.issues
    loaded.schemas["geo.Geometries"] = loaded.schemas["geo.Geometries"].model_copy(
        update={"views": None}
    )
    removal = plan_migration(
        MigrationPlanRequest(
            store="main",
            before=plan.after,
            target=loaded,
            observation=DatabaseObservation(
                database="main", tables=[observed], views=plan.after.views, extensions=["postgis"]
            ),
        )
    )
    assert removal.ready, removal.issues
    assert [change.kind for change in removal.changes] == ["drop-view"]
