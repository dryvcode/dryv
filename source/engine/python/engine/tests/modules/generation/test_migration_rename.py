from dryv.engine.contracts.generation.migrations import MigrationPlanRequest
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.migrations import plan_migration, storage_snapshot
from dryv.engine.modules.semantic.loading import load
from tests.modules.generation.test_migration_integrity import observed
from tests.support.paths import REPOSITORY_ROOT


def test_rename_needs_unambiguous_lineage_and_is_idempotent() -> None:
    ir = load(REPOSITORY_ROOT / "source/sdk/tests/fixtures/projects/axum-mixed/dryv.ir.yaml")
    assert isinstance(ir, DryvIR)
    before = storage_snapshot(ir, "main")
    fields = ir.schemas["shelf.Offer"].fields
    original = fields.pop("recipient")
    fields["annotation"] = original
    request = MigrationPlanRequest(
        store="main", before=before, observation=observed(before), target=ir
    )
    assert not plan_migration(request).ready
    fields["annotation"] = original.model_copy(update={"renamed_from": "recipient"})
    change = plan_migration(request)
    assert change.ready, change.issues
    assert [(step.kind, step.previous_name) for step in change.changes] == [
        ("rename-column", "recipient")
    ]
    repeat = plan_migration(
        request.model_copy(update={"before": change.after, "observation": observed(change.after)})
    )
    assert repeat.ready and not repeat.changes
    fields["other"] = fields["annotation"]
    assert any("unsafe rename" in issue for issue in plan_migration(request).issues)
