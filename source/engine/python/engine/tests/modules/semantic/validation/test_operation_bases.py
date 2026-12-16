"""Operation bases: one abstract parent, resolved into the effective operations."""

from typing import Any

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.operation_bases import resolve_operation_bases
from dryv.engine.modules.semantic.validation import validate_runtime_ir

GROUP = {"$ref": "#/groups/things"}


def _ir(operations: dict[str, Any]) -> DryvIR:
    return DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "test",
            "info": {"title": "Test", "version": "1"},
            "groups": {"things": {}},
            "operations": operations,
        }
    )


def _codes(ir: DryvIR) -> set[str]:
    return {item.code for item in validate_runtime_ir(ir).diagnostics}


def test_a_child_gets_the_tags_failures_and_execution_of_its_base() -> None:
    ir = _ir(
        {
            "Base": {
                "group": GROUP,
                "abstract": True,
                "tags": ["audited"],
                "access": {"authenticated": True},
                "execution": {"timeout": {"seconds": 5}},
            },
            "Middle": {
                "group": GROUP,
                "abstract": True,
                "extends": {"$ref": "#/operations/Base"},
                "tags": ["internal"],
            },
            "Save": {
                "group": GROUP,
                "extends": {"$ref": "#/operations/Middle"},
                "tags": ["mine"],
            },
        }
    )

    effective = resolve_operation_bases(ir)

    assert list(effective.operations) == ["Save"]
    save = effective.operations["Save"]
    assert save.tags == ["audited", "internal", "mine"]
    assert save.access.authenticated is True
    assert save.execution.timeout == ir.operations["Base"].execution.timeout
    assert save.extends is not None and save.extends.ref == "#/operations/Middle"


def test_the_closest_setting_wins() -> None:
    ir = _ir(
        {
            "Base": {"group": GROUP, "abstract": True, "execution": {"timeout": {"seconds": 5}}},
            "Save": {
                "group": GROUP,
                "extends": {"$ref": "#/operations/Base"},
                "execution": {"timeout": {"seconds": 9}},
            },
        }
    )

    save = resolve_operation_bases(ir).operations["Save"]
    assert save.execution.timeout == ir.operations["Save"].execution.timeout


def test_base_rules_are_diagnosed() -> None:
    concrete_parent = _ir(
        {
            "Parent": {"group": GROUP},
            "Child": {"group": GROUP, "extends": {"$ref": "#/operations/Parent"}},
        }
    )
    assert "ir.operation.parent_concrete" in _codes(concrete_parent)

    cycle = _ir(
        {
            "A": {"group": GROUP, "abstract": True, "extends": {"$ref": "#/operations/B"}},
            "B": {"group": GROUP, "abstract": True, "extends": {"$ref": "#/operations/A"}},
        }
    )
    assert "ir.operation.inheritance_cycle" in _codes(cycle)

    missing = _ir({"A": {"group": GROUP, "extends": {"$ref": "#/operations/Nope"}}})
    assert "ir.operation.unresolved_parent" in _codes(missing)

    body = _ir(
        {
            "Base": {
                "group": GROUP,
                "abstract": True,
                "input": {
                    "fields": [{"name": "a", "value": {"$ref": "#/properties/primitives/Text"}}]
                },
            }
        }
    )
    assert "ir.operation.base_body" in _codes(body)


def _scopes(groups: dict[str, Any], features: dict[str, Any] | None = None) -> DryvIR:
    return DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "test",
            "info": {"title": "Test", "version": "1"},
            "groups": groups,
            "features": features or {},
        }
    )


def test_group_and_feature_bases_are_resolved_and_checked() -> None:
    from dryv.engine.modules.semantic.scope_bases import resolve_scope_bases

    ir = _scopes(
        {
            "Base": {"abstract": True, "tags": ["shared"], "description": "base"},
            "Docs": {"extends": {"$ref": "#/groups/Base"}, "tags": ["docs"]},
        },
        {
            "Mark": {"group": {"$ref": "#/groups/Docs"}, "abstract": True, "tags": ["m"]},
            "Save": {
                "group": {"$ref": "#/groups/Docs"},
                "extends": {"$ref": "#/features/Mark"},
            },
        },
    )
    effective = resolve_scope_bases(ir)
    assert list(effective.groups) == ["Docs"] and list(effective.features) == ["Save"]
    assert effective.groups["Docs"].tags == ["docs", "shared"]
    assert effective.groups["Docs"].description == "base"
    assert effective.features["Save"].tags == ["m"]
    assert _codes(ir) == set()


def test_scope_base_rules_are_diagnosed() -> None:
    concrete = _scopes({"A": {}, "B": {"extends": {"$ref": "#/groups/A"}}})
    assert "ir.group.parent_concrete" in _codes(concrete)
    member = _scopes({"A": {"abstract": True}}, {"F": {"group": {"$ref": "#/groups/A"}}})
    assert "ir.group.base_member" in _codes(member)
    cycle = _scopes(
        {
            "A": {"abstract": True, "extends": {"$ref": "#/groups/B"}},
            "B": {"abstract": True, "extends": {"$ref": "#/groups/A"}},
        }
    )
    assert "ir.group.inheritance_cycle" in _codes(cycle)
