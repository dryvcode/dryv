"""Persistence must carry constraints from reusable property types into migrations."""

import asyncio
import re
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
from dryv.engine.contracts.generation.migrations.patterns import (
    IP_ADDRESS_PATTERN,
    reviewed_matches,
)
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


@pytest.mark.parametrize(
    ("expressions", "accepted", "rejected"),
    [
        (
            [r"^[^\x00-\x1f\x7f]+$", r"\S"],
            ["Zoë", "  一  ", "name with spaces"],
            ["", " ", "\u202f", "a\tb", "a\rb", "a\nb", "a\x7f"],
        ),
        (
            [r"^[^\s\x00-\x1f\x7f]+$"],
            ["token-123", "ß"],
            ["", "two words", "a\u00a0b", "a\u2009b", "\x01", "a\r"],
        ),
        (
            [r"^[a-z0-9]+(?:[._-][a-z0-9]+)*(?::[a-z0-9]+(?:[._-][a-z0-9]+)*)*$"],
            ["user:read", "sign-in:email", "repo.v1:write_data"],
            [":", "a:", "a::b", "a.-b", "a:\rb", "a B"],
        ),
    ],
)
def test_reviewed_line_rules_preserve_every_match(
    expressions: list[str], accepted: list[str], rejected: list[str]
) -> None:
    ir = constrained()
    text = ir.properties.primitives["Text"]
    rule = PatternConstraint(match=expressions, deny=["\r", "\n"])
    ir.properties.primitives["Text"] = text.model_copy(update={"pattern": rule})
    snapshot = storage_snapshot(ir, "main")
    assert not snapshot.unsupported
    checks = [check_context(c).tokens for c in snapshot.tables[0].checks]
    owner = next(
        c for c in checks if any(t.field == "owner" and t.kind == "character-count" for t in c)
    )
    patterns = [t.literal.text for t in owner if t.literal and t.literal.kind == "string"]
    assert len(patterns) == len(expressions)
    assert sum(t.operator == "matches" for t in owner) == len(expressions)
    for value in accepted + rejected:
        assert all(re.search(pattern, value) for pattern in patterns) == (value in accepted)


def test_git_ids_require_full_lowercase_hex_and_explicit_line_exclusions() -> None:
    rule = r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$"
    assert reviewed_matches([rule], None) is None
    assert reviewed_matches([rule], ["\n", "\r"]) == (rule,)
    ir = constrained()
    text = ir.properties.primitives["Text"]
    pattern = PatternConstraint(match=[rule], deny=["\n", "\r"])
    ir.properties.primitives["Text"] = text.model_copy(update={"pattern": pattern})
    snapshot = storage_snapshot(ir, "main")
    assert not snapshot.unsupported
    tokens = [t for check in snapshot.tables[0].checks for t in check_context(check).tokens]
    assert any(t.literal and t.literal.text == rule for t in tokens)
    for width in (40, 64):
        assert re.fullmatch(rule, "a" * width)
        for invalid in ["A" * width, "x" * width, "0" * (width - 1), "a" * width + "\n"]:
            assert not re.fullmatch(rule, invalid)


def test_text_type_enforces_nul_exclusion_and_keeps_length_checks() -> None:
    ir = constrained()
    baseline = storage_snapshot(ir, "main")
    assert any(
        t.kind == "character-count"
        for c in baseline.tables[0].checks
        for t in check_context(c).tokens
    )
    text = ir.properties.primitives["Text"]
    rule = PatternConstraint(match=[r"^[^\x00]*$"])
    ir.properties.primitives["Text"] = text.model_copy(update={"pattern": rule})
    snapshot = storage_snapshot(ir, "main")
    assert not snapshot.unsupported
    assert snapshot.tables[0].checks == baseline.tables[0].checks


def test_address_check_allows_both_families_and_rejects_unreviewed_variations() -> None:
    expressions = reviewed_matches([IP_ADDRESS_PATTERN], ["\n", "\r"])
    assert expressions == (IP_ADDRESS_PATTERN,)
    for address in [
        "127.0.0.1",
        "::",
        "::1",
        "fe80::a",
        "2001:db8:1:2:3:4:5:6",
        "::ffff:192.0.2.1",
    ]:
        assert re.fullmatch(expressions[0], address)
    for address in ["256.0.0.1", "01.2.3.4", "1::2::3", "::1%eth0", "::1\n", "127.0.0.1:80"]:
        assert not re.fullmatch(expressions[0], address)
    assert not reviewed_matches([IP_ADDRESS_PATTERN.replace("25[0-5]", "25[0-9]")], ["\n", "\r"])


@pytest.mark.parametrize(
    "rule",
    [
        PatternConstraint(match=[r"^[^\s\x00-\x1f\x7f]+$"]),
        PatternConstraint(match=[r"^[^\s\x00-\x1f\x7f]+$"], deny=["\n", "\r", "other"]),
        PatternConstraint(match=[r"^[^\x00-\x1f\x7f]+$"], deny=["\n", "\r"]),
        PatternConstraint(match=[r"^[^\x00-\x1f\x7f]+$", r"\S"], deny=["\n", "\r"], starts=["a"]),
        PatternConstraint(match=[r"^[^\x00]*$"], deny=["b"]),
        PatternConstraint(match=[r"^[^\x00]*$"], ends=["b"]),
        PatternConstraint(match=[r"^[^\x00]*$", "a"]),
        PatternConstraint(match=[r"^(?:[0-9a-f]{40}|[0-9a-f]{63})$"], deny=["\n", "\r"]),
        PatternConstraint(match=["^[0-9]{6}$"], allow=[".+"]),
    ],
)
def test_partial_review_never_drops_an_extra_condition(rule: PatternConstraint) -> None:
    ir = fixture()
    text = ir.properties.primitives["Text"]
    ir.properties.primitives["Text"] = text.model_copy(update={"pattern": rule})
    assert any(
        "pattern requires a reviewed" in issue for issue in storage_snapshot(ir, "main").unsupported
    )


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


def test_digits_with_inherited_line_exclusions() -> None:
    digits = r"^[0-9]{6}$"
    assert reviewed_matches([digits], ["\n", "\r"]) == (digits,)
    assert reviewed_matches([digits], ["\n", "\r", "3"]) is None


def test_address_kind_has_the_same_wire_and_storage_boundaries() -> None:
    from dryv.engine.modules.semantic.validation.common.primitive_values import (
        _string_format_matches,
    )

    for address in ["192.0.2.1", "::1", "2001:db8::2", "::ffff:192.0.2.4"]:
        assert _string_format_matches("ip", address)
        assert re.fullmatch(IP_ADDRESS_PATTERN, address)
    for invalid in ["01.2.3.4", "example.org", "1::2::3", "::1%en1", "2001::\n"]:
        assert not _string_format_matches("ip", invalid)
        assert not re.fullmatch(IP_ADDRESS_PATTERN, invalid)
