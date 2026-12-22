"""Rules of the `rpc` Operation facet: method shape, uniqueness, ownership, and the contract round trip."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.operations import rpc_method
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def _operation(rpc: dict[str, Any] | None, *, feature: bool = True) -> dict[str, Any]:
    value: dict[str, Any] = {
        "group": {"$ref": "#/groups/files"},
        "facets": {} if rpc is None else {"rpc": rpc},
    }
    if feature:
        value["feature"] = {"$ref": "#/features/files.Sync"}
    return value


def _ir(operations: dict[str, Any], *, failures: tuple[str, ...] = ()) -> DryvIR:
    return DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "rpc-facet",
            "info": {"title": "Rpc", "version": "1"},
            "groups": {"files": {}},
            "features": {"files.Sync": {"group": {"$ref": "#/groups/files"}}},
            "failures": {
                name: {"group": {"$ref": "#/groups/files"}, "code": "UNAVAILABLE"}
                for name in failures
            },
            "operations": operations,
        }
    )


def _codes(operations: dict[str, Any]) -> list[str]:
    return [item.code for item in validate_runtime_ir(_ir(operations)).diagnostics]


def test_the_default_method_is_feature_dot_operation_and_an_explicit_method_overrides_it() -> None:
    ir = _ir(
        {
            "Push": _operation({}),
            "Pull": _operation({"method": "files.fetch"}),
            "Idle": _operation(None),
        }
    )
    assert rpc_method("Push", ir.operations["Push"]) == "Sync.Push"
    assert rpc_method("Pull", ir.operations["Pull"]) == "files.fetch"
    assert rpc_method("Idle", ir.operations["Idle"]) is None


def test_a_valid_rpc_facet_raises_no_rpc_diagnostic() -> None:
    codes = _codes({"Push": _operation({}), "Pull": _operation({"method": "files.fetch"})})
    assert not [code for code in codes if code.startswith("ir.rpc.")]


def test_rpc_failure_code_uniqueness_applies_to_distinct_rpc_failures() -> None:
    operations = {
        "Push": {**_operation({}), "failures": [{"$ref": "#/failures/Offline"}]},
        "Pull": {**_operation({}), "failures": [{"$ref": "#/failures/Offline"}]},
        "Local": {**_operation(None), "failures": [{"$ref": "#/failures/Other"}]},
    }

    def duplicates() -> int:
        report = validate_runtime_ir(_ir(operations, failures=("Offline", "Other")))
        return sum(d.code == "ir.rpc.failure_code_duplicate" for d in report.diagnostics)

    assert duplicates() == 0
    operations["Local"]["facets"] = {"rpc": {}}
    assert duplicates() == 1


def test_duplicate_methods_are_rejected() -> None:
    codes = _codes(
        {"Push": _operation({"method": "files.go"}), "Pull": _operation({"method": "files.go"})}
    )
    assert codes.count("ir.rpc.method_duplicate") == 1
    # An explicit method that equals another Operation's default collides too.
    codes = _codes({"Push": _operation({}), "Pull": _operation({"method": "Sync.Push"})})
    assert "ir.rpc.method_duplicate" in codes


@pytest.mark.parametrize("method", ["rpc.thing", "rpc.", "files..x", ".files", "files.", "a b"])
def test_invalid_or_reserved_methods_are_rejected(method: str) -> None:
    # The contract pattern catches malformed text; the reserved `rpc.` prefix is a validation rule.
    try:
        operations = {"Push": _operation({"method": method})}
        codes = _codes(operations)
    except ValidationError:
        return
    assert "ir.rpc.method_invalid" in codes


def test_an_rpc_operation_must_belong_to_a_feature() -> None:
    assert "ir.rpc.feature_required" in _codes({"Push": _operation({}, feature=False)})


def test_unknown_rpc_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        _ir({"Push": _operation({"path": "/x"})})
