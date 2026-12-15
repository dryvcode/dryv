from __future__ import annotations

from typing import Any

import yaml

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from tests.support.paths import FIXTURES_ROOT

_FIXTURE = FIXTURES_ROOT / "validator" / "canonical_ir.yaml"


def _codes(*limits: dict[str, Any]) -> set[str]:
    data = yaml.safe_load(_FIXTURE.read_text(encoding="utf-8"))
    data["operations"]["CreateRequest"]["execution"]["rate_limits"] = list(limits)
    result = validate_runtime_ir(DryvIR.model_validate(data))
    return {item.code for item in result.diagnostics}


def _limit(key: dict[str, Any], count: int = 10) -> dict[str, Any]:
    return {"key": key, "limit": count, "window": {"seconds": 60}}


def test_independent_keys_may_share_a_window() -> None:
    codes = _codes(_limit({"trusted": "client_address"}), _limit({"trusted": "caller"}, 100))

    assert not {code for code in codes if code.startswith("ir.execution.rate_")}


def test_one_key_and_window_is_declared_once() -> None:
    key = {"trusted": "caller"}

    assert "ir.execution.rate_limit_duplicate" in _codes(_limit(key), _limit(key, 100))


def test_a_key_must_name_an_input_of_the_same_operation() -> None:
    key = {"$ref": "#/operations/ListProviders", "direction": "input"}

    assert "ir.execution.rate_key_invalid" in _codes(_limit(key))
