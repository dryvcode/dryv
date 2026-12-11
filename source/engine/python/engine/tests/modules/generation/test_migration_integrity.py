from pathlib import Path

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.generation.migrations import (
    DatabaseObservation,
    MigrationPlanRequest,
    MigrationVerificationInput,
    ObservedTable,
    StorageSnapshot,
)
from dryv.engine.contracts.generation.migrations.checks import CheckLiteral, CheckNode
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.properties import EnumMember
from dryv.engine.modules.generation.migrations import plan_migration, storage_snapshot
from dryv.engine.modules.generation.migrations.planning import verify_migration
from dryv.engine.modules.semantic.loading import load


def fixture() -> DryvIR:
    root = Path(__file__).resolve().parents[7]
    ir = load(root / "source/engine/python/engine/tests/fixtures/ir/integrity.ir.yaml")
    assert isinstance(ir, DryvIR)
    return ir


def observed(snapshot: StorageSnapshot) -> DatabaseObservation:
    return DatabaseObservation(
        database="proof",
        comments=snapshot.comments,
        tables=[
            ObservedTable.model_validate(table.model_dump(exclude={"schema_ref"}))
            for table in snapshot.tables
        ],
    )


def test_enum_partitioning_and_conditional_checks_are_typed_and_deterministic() -> None:
    ir = fixture()
    request = MigrationPlanRequest(
        store="main",
        before=StorageSnapshot(store="main"),
        target=ir,
        observation=DatabaseObservation(database="proof"),
    )
    plan = plan_migration(request)
    assert plan.ready, plan.issues
    assert plan == plan_migration(request)
    assert len(plan.after.tables[0].checks) == 4
    assert len([change for change in plan.changes if change.kind == "add-check"]) == 4
    assert plan.after.tables[0].partitioning is not None
    assert any(
        comment.kind == "constraint"
        and comment.description == "An institution's seats must be positive"
        for comment in plan.after.comments
    )
    assert verify_migration(
        MigrationVerificationInput(expected=plan.after, observation=observed(plan.after))
    ).matches


def test_enum_changes_require_reviewed_constraint_replacement() -> None:
    ir = fixture()
    before = storage_snapshot(ir, "main")
    enum = ir.properties.enums["records.Kind"]
    ir.properties.enums["records.Kind"] = enum.model_copy(
        update={"values": {**enum.values, "individual": EnumMember(value="individual")}}
    )
    plan = plan_migration(
        MigrationPlanRequest(store="main", before=before, target=ir, observation=observed(before))
    )
    assert not plan.ready
    assert [change.kind for change in plan.changes] == ["drop-check", "add-check"]
    assert plan.changes[0].intervention_required
    assert not plan.changes[1].intervention_required


def test_check_description_removal_keeps_integrity_and_detects_manual_drift() -> None:
    ir = fixture()
    before = storage_snapshot(ir, "main")
    schema = ir.schemas["records.Entry"]
    assert schema.invariants is not None
    ir.schemas["records.Entry"] = schema.model_copy(
        update={
            "invariants": [
                invariant.model_copy(update={"description": None})
                for invariant in schema.invariants
            ]
        }
    )
    plan = plan_migration(
        MigrationPlanRequest(store="main", before=before, target=ir, observation=observed(before))
    )
    assert plan.ready, plan.issues
    assert [change.kind for change in plan.changes] == ["set-comment"]
    assert plan.changes[0].comment is not None and plan.changes[0].comment.description is None
    table = before.tables[0]
    changed = table.checks[0].model_copy(
        update={
            "rule": CheckNode(kind="literal", literal=CheckLiteral(kind="boolean", text="true"))
        }
    )
    live = observed(before).model_copy(
        update={
            "tables": [
                ObservedTable.model_validate(
                    table.model_copy(update={"checks": [changed, *table.checks[1:]]}).model_dump(
                        exclude={"schema_ref"}
                    )
                )
            ]
        }
    )
    assert not verify_migration(
        MigrationVerificationInput(expected=before, observation=live)
    ).matches


def test_arbitrary_check_operators_and_nonfinite_literals_are_rejected() -> None:
    with pytest.raises(ValidationError):
        CheckNode.model_validate({"kind": "operation", "operator": "raw-sql", "children": []})
    with pytest.raises(ValidationError):
        CheckLiteral(kind="number", text="NaN")


def test_null_equal_unique_indexes_survive_snapshot_planning_and_drift() -> None:
    from dryv.engine.contracts.generation.migrations import IndexSnapshot
    from dryv.engine.contracts.semantic.definitions.schema_storage import SchemaStorageIndex

    ir = fixture()
    name = next(iter(ir.schemas))
    # This domain is partitioned: the unique index contains its authored primary key.
    schema = ir.schemas[name]
    assert schema.facets is not None and schema.facets.storage is not None
    columns = list(schema.facets.storage.primary_key or ["id"])
    index = SchemaStorageIndex(
        name="null_equal_keys", fields=columns, unique=True, nulls_not_distinct=True
    )
    ir.schemas[name] = schema.model_copy(
        update={
            "facets": schema.facets.model_copy(
                update={"storage": schema.facets.storage.model_copy(update={"indexes": [index]})}
            )
        }
    )
    after = storage_snapshot(ir, "main")
    selected = next(
        index
        for table in after.tables
        for index in table.indexes
        if index.name == "null_equal_keys"
    )
    assert selected.nulls_not_distinct
    assert selected.model_dump()["nulls_not_distinct"] is True
    assert (
        "nulls_not_distinct"
        not in IndexSnapshot(name="ordinary", columns=["id"], unique=True).model_dump()
    )
    changed = selected.model_copy(update={"nulls_not_distinct": False})
    observation = observed(after)
    observation.tables[0].indexes[0] = changed
    assert not verify_migration(
        MigrationVerificationInput(expected=after, observation=observation)
    ).matches
    with pytest.raises(ValidationError, match="unique"):
        SchemaStorageIndex(fields=["id"], nulls_not_distinct=True)
