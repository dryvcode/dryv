from pathlib import Path

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.generation.migrations import (
    DatabaseObservation,
    MigrationPlanRequest,
    MigrationVerificationInput,
    ObservedTable,
    StorageComment,
    StorageSnapshot,
)
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.migrations import plan_migration, storage_snapshot
from dryv.engine.modules.generation.migrations.comments import comment_key
from dryv.engine.modules.generation.migrations.planning import verify_migration
from dryv.engine.modules.semantic.loading import load


def described_ir() -> DryvIR:
    root = Path(__file__).resolve().parents[7]
    ir = load(root / "source/engine/python/engine/tests/fixtures/ir/comments.ir.yaml")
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


def test_initial_comments_follow_objects_and_preserve_exact_metadata() -> None:
    ir = described_ir()
    request = MigrationPlanRequest(
        store="main",
        before=StorageSnapshot(store="main"),
        target=ir,
        observation=DatabaseObservation(database="proof"),
    )
    plan = plan_migration(request)
    assert plan.ready, plan.issues
    assert plan == plan_migration(request)
    comments = [change.comment for change in plan.changes if change.kind == "set-comment"]
    assert len(comments) == 5
    assert {comment.kind for comment in comments if comment is not None} == {
        "namespace",
        "table",
        "column",
        "constraint",
        "index",
    }
    assert plan.changes[-5:] == [change for change in plan.changes if change.kind == "set-comment"]
    column = next(comment for comment in plan.after.comments if comment.kind == "column")
    assert column.description == "Name chosen for this customer"
    assert (
        next(comment for comment in plan.after.comments if comment.kind == "namespace").description
        == ir.stores["main"].namespace_descriptions["domain"]
    )


def test_only_comment_changes_are_safe_and_removals_stay_owned() -> None:
    ir = described_ir()
    before = storage_snapshot(ir, "main")
    ir.schemas["domain.Customer"] = ir.schemas["domain.Customer"].model_copy(
        update={"description": "Updated"}
    )
    plan = plan_migration(
        MigrationPlanRequest(store="main", before=before, target=ir, observation=observed(before))
    )
    assert plan.ready, plan.issues
    assert len(plan.changes) == 1
    assert plan.changes[0].kind == "set-comment"
    assert not plan.changes[0].intervention_required
    assert plan.changes[0].comment is not None and plan.changes[0].comment.description == "Updated"
    ir.schemas["domain.Customer"] = ir.schemas["domain.Customer"].model_copy(
        update={"description": None}
    )
    removal = plan_migration(
        MigrationPlanRequest(store="main", before=before, target=ir, observation=observed(before))
    )
    assert removal.ready, removal.issues
    assert len(removal.changes) == 1
    assert removal.changes[0].comment is not None and removal.changes[0].comment.description is None
    assert not verify_migration(
        MigrationVerificationInput(expected=removal.after, observation=observed(before))
    ).matches
    assert verify_migration(
        MigrationVerificationInput(expected=removal.after, observation=observed(removal.after))
    ).matches
    again = plan_migration(
        MigrationPlanRequest(
            store="main", before=removal.after, target=ir, observation=observed(removal.after)
        )
    )
    assert again.ready and not again.changes


def test_unrelated_comments_are_preserved_but_managed_drift_blocks_planning() -> None:
    ir = described_ir()
    before = storage_snapshot(ir, "main")
    live = observed(before)
    extra = StorageComment(
        kind="column", namespace="domain", table="customers", name="id", description="DBA note"
    )
    live = live.model_copy(update={"comments": [*live.comments, extra]})
    plan = plan_migration(
        MigrationPlanRequest(store="main", before=before, target=ir, observation=live)
    )
    assert plan.ready and not plan.changes
    altered = live.model_copy(
        update={
            "comments": [
                item.model_copy(update={"description": "manual edit"})
                if comment_key(item) == comment_key(before.comments[0])
                else item
                for item in live.comments
            ]
        }
    )
    drift = plan_migration(
        MigrationPlanRequest(store="main", before=before, target=ir, observation=altered)
    )
    assert not drift.ready
    assert any("description differs" in issue for issue in drift.issues)


def test_property_description_is_a_fallback_for_field_description() -> None:
    ir = described_ir()
    field = ir.schemas["domain.Customer"].fields["name"]
    ir.schemas["domain.Customer"].fields["name"] = field.model_copy(update={"description": None})
    assert (
        next(
            item for item in storage_snapshot(ir, "main").comments if item.kind == "column"
        ).description
        == "Shared name meaning"
    )


def test_empty_metadata_is_omitted_from_old_snapshot_wire_shape() -> None:
    assert "comments" not in StorageSnapshot(store="main").model_dump(mode="json")


@pytest.mark.parametrize(
    "payload",
    [
        {"kind": "namespace", "namespace": "domain", "table": "customers"},
        {"kind": "column", "namespace": "domain", "table": "customers"},
        {"kind": "table", "namespace": "domain", "table": "customers", "name": "id"},
        {
            "kind": "table",
            "namespace": "domain",
            "table": "customers",
            "description": "nul\x00text",
        },
    ],
)
def test_invalid_comment_targets_fail_at_the_boundary(payload: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        StorageComment.model_validate(payload)


def test_empty_description_means_postgresql_comment_removal() -> None:
    comment = StorageComment(kind="table", namespace="domain", table="customers", description="")
    assert comment.description is None


def test_replaced_index_reapplies_unchanged_description() -> None:
    ir = described_ir()
    before = storage_snapshot(ir, "main")
    customer = ir.schemas["domain.Customer"]
    assert customer.facets is not None and customer.facets.storage is not None
    storage = customer.facets.storage
    assert storage.indexes is not None
    ir.schemas["domain.Customer"] = customer.model_copy(
        update={
            "facets": customer.facets.model_copy(
                update={
                    "storage": storage.model_copy(
                        update={"indexes": [storage.indexes[0].model_copy(update={"unique": True})]}
                    )
                }
            )
        }
    )
    plan = plan_migration(
        MigrationPlanRequest(store="main", before=before, target=ir, observation=observed(before))
    )
    assert [change.kind for change in plan.changes] == ["drop-index", "create-index", "set-comment"]
    assert (
        plan.changes[-1].comment is not None
        and plan.changes[-1].comment.description == "Find a customer by name"
    )
