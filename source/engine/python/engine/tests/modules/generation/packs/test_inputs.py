from __future__ import annotations

import pytest

from dryv.engine.contracts.generation.packs import PackInputDeclaration
from dryv.engine.modules.generation.planning.models import PlanningError
from dryv.engine.modules.generation.planning.resolution.inputs import _resolve_inputs


def test_resolve_inputs_uses_supplied_values_and_defaults() -> None:
    declarations = {
        "package_name": PackInputDeclaration(type="string", required=True),
        "emit_validation": PackInputDeclaration(type="boolean", default=True),
        "tags": PackInputDeclaration(type="string[]", default=[]),
    }

    resolved = _resolve_inputs(declarations, {"package_name": "@example/api"})

    assert resolved == {
        "package_name": "@example/api",
        "emit_validation": True,
        "tags": [],
    }


def test_resolve_inputs_rejects_unknown_missing_and_mismatched_values() -> None:
    declarations = {"package_name": PackInputDeclaration(type="string", required=True)}

    with pytest.raises(PlanningError) as unknown:
        _resolve_inputs(declarations, {"package_name": "x", "unknown": True})
    assert unknown.value.code == "pack.inputs.unknown"

    with pytest.raises(PlanningError) as missing:
        _resolve_inputs(declarations, {})
    assert missing.value.code == "pack.inputs.missing"

    with pytest.raises(PlanningError) as mismatch:
        _resolve_inputs(declarations, {"package_name": 42})
    assert mismatch.value.code == "pack.inputs.type_mismatch"


def test_required_input_may_be_satisfied_by_a_typed_default() -> None:
    declarations = {
        "package_name": PackInputDeclaration(type="string", required=True, default="@example/api")
    }

    assert _resolve_inputs(declarations, {}) == {"package_name": "@example/api"}


def test_allowed_values_are_enforced() -> None:
    declarations = {
        "naming_strategy": PackInputDeclaration(
            type="string", default="snake", allowed=["snake", "camel"]
        )
    }

    assert _resolve_inputs(declarations, {"naming_strategy": "camel"}) == {
        "naming_strategy": "camel"
    }

    with pytest.raises(PlanningError) as invalid:
        _resolve_inputs(declarations, {"naming_strategy": "pascal"})
    assert invalid.value.code == "pack.inputs.allowed"


def test_default_must_satisfy_allowed_values() -> None:
    with pytest.raises(ValueError, match="default"):
        PackInputDeclaration(type="string", default="pascal", allowed=["snake", "camel"])
