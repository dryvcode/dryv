"""Persistence must carry constraints from reusable property types into migrations."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.generation.migrations import (
    DatabaseObservation,
    MigrationPlanRequest,
    MigrationRenderRequest,
    StorageSnapshot,
)
from dryv.engine.contracts.generation.migrations.checks import CheckLiteral, CheckNode
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.constraints import (
    LengthConstraint,
    PatternConstraint,
    RangeConstraint,
)
from dryv.engine.contracts.semantic.definitions.schemas import FieldArray
from dryv.engine.modules.generation.migrations import plan_migration, storage_snapshot
from dryv.engine.modules.generation.migrations.checks import check_context
from dryv.engine.modules.generation.migrations.rendering import render_migration
from tests.modules.generation.test_migration_integrity import fixture, observed


def constrained() -> DryvIR:
    ir = fixture()
    primitive = ir.properties.primitives
    primitive["Text"] = primitive["Text"].model_copy(
        update={"length": LengthConstraint(min=1, max=64)}
    )
    primitive["Count"] = primitive["Count"].model_copy(
        update={"range": RangeConstraint(min=0, max=100)}
    )
    fields = ir.schemas["records.Entry"].fields
    fields["allowed"] = fields["kind"].model_copy(
        update={"array": FieldArray(min=1, max=4), "nullable": True}
    )
    return ir


def test_preserve_bounds_nullable_arrays_and_member_identity() -> None:
    ir = constrained()
    snapshot = storage_snapshot(ir, "main")
    assert not snapshot.unsupported
    table = snapshot.tables[0]
    assert next(c for c in table.columns if c.name == "allowed").type == "text[]"
    checks = [check_context(c).tokens for c in table.checks if c.name.startswith("dryv_field_")]
    tokens = [token for check in checks for token in check]
    allowed = next(token for token in tokens if token.kind == "enum-array")
    assert allowed.field == "allowed"
    assert allowed.members == ["country", "feature", "institution"]
    assert any(t.kind == "element-count" and t.field == "allowed" for t in tokens)
    assert any(t.kind == "character-count" and t.field == "owner" for t in tokens)
    for name in ("allowed", "seats"):
        rule = next(check for check in checks if any(t.field == name for t in check))
        assert any(t.literal and t.literal.kind == "null" for t in rule)
        assert any(t.operator == "or" for t in rule)
    assert {t.literal.text for t in tokens if t.literal and t.literal.kind == "number"} == {
        "0",
        "1",
        "4",
        "64",
        "100",
    }


def test_changing_an_exact_length_requires_review_before_replacing_checks() -> None:
    ir = constrained()
    before = storage_snapshot(ir, "main")
    text = ir.properties.primitives["Text"]
    ir.properties.primitives["Text"] = text.model_copy(update={"length": LengthConstraint(exact=2)})
    plan = plan_migration(
        MigrationPlanRequest(store="main", before=before, target=ir, observation=observed(before))
    )
    assert not plan.ready
    assert {change.kind for change in plan.changes} == {"add-check", "drop-check"}
    assert all(
        change.intervention_required for change in plan.changes if change.kind == "drop-check"
    )


@pytest.mark.parametrize("pattern", ["^[0-9a-f]{64}$", "^[0-9]{6}$", "^[a-z0-9]+([.-][a-z0-9]+)*$"])
def test_supported_ascii_patterns_reach_the_pack(pattern: str) -> None:
    ir = fixture()
    text = ir.properties.primitives["Text"]
    ir.properties.primitives["Text"] = text.model_copy(
        update={"pattern": PatternConstraint(match=[pattern])}
    )
    snapshot = storage_snapshot(ir, "main")
    assert not snapshot.unsupported
    tokens = [token for c in snapshot.tables[0].checks for token in check_context(c).tokens]
    assert any(t.operator == "matches" for t in tokens)
    assert any(t.literal and t.literal.text == pattern for t in tokens)


def test_unknown_patterns_and_unsupported_arrays_block_planning() -> None:
    ir = fixture()
    text = ir.properties.primitives["Text"]
    ir.properties.primitives["Text"] = text.model_copy(
        update={"pattern": PatternConstraint(match=["^.+$"])}
    )
    fields = ir.schemas["records.Entry"].fields
    fields["aliases"] = fields["owner"].model_copy(update={"array": FieldArray()})
    problems = storage_snapshot(ir, "main").unsupported
    assert any("owner: pattern" in issue for issue in problems)
    assert any("aliases: supply a reviewed storage mapping" in issue for issue in problems)


@pytest.mark.parametrize(
    "pattern", [".*", "^[a-z0-9]+(.[a-z0-9]+)*$", "^[a-z0-9]+([.-][a-z0-9]+)*$\n"]
)
def test_untrusted_snapshots_cannot_supply_arbitrary_regular_expressions(pattern: str) -> None:
    with pytest.raises(ValidationError, match="fixed-width"):
        CheckNode(
            kind="operation",
            operator="matches",
            children=[
                CheckNode(kind="field", field="email"),
                CheckNode(kind="literal", literal=CheckLiteral(kind="string", text=pattern)),
            ],
        )


def test_older_packs_cannot_silently_drop_field_checks() -> None:
    plan = plan_migration(
        MigrationPlanRequest(
            store="main",
            before=StorageSnapshot(store="main"),
            target=constrained(),
            observation=DatabaseObservation(database="proof"),
        )
    )
    assert plan.ready, plan.issues
    request = MigrationRenderRequest.model_validate(
        {
            "plan": plan,
            "pack": {
                "version": "dryv.pack/v1alpha1",
                "key": "original",
                "source": "migrations",
                "info": {"title": "Original checks", "version": "0.1.0"},
                "migrations": {
                    "up": "up.sql.j2",
                    "supports": sorted({c.kind for c in plan.changes}),
                },
            },
            "resources": (),
        }
    )
    renderer = AsyncMock()
    with pytest.raises(ValueError, match="must support field-checks"):
        asyncio.run(render_migration(request, renderer))
    renderer.provider.assert_not_called()
