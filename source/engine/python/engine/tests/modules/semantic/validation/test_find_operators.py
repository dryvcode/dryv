"""A text filter or search on a boolean property is refused at the field."""

from __future__ import annotations

from typing import Any

import pytest

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation import validate_runtime_ir

_FLAG = "#/properties/primitives/Flag"


def _codes(find: dict[str, Any]) -> list[str]:
    ir = DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "find",
            "info": {"title": "Find", "version": "1"},
            "groups": {"g": {}},
            "properties": {
                "primitives": {"Flag": {"group": {"$ref": "#/groups/g"}, "type": "boolean"}}
            },
            "schemas": {
                "Item": {
                    "group": {"$ref": "#/groups/g"},
                    "fields": {"flag": {"kind": "property", "ref": _FLAG, "find": find}},
                }
            },
        }
    )
    return [item.code for item in validate_runtime_ir(ir).diagnostics if item.severity == "error"]


@pytest.mark.parametrize("operator", ["contains", "starts-with", "ends-with"])
def test_text_filters_are_refused_on_a_boolean(operator: str) -> None:
    assert _codes({"filter": [operator]}) == ["ir.field.find_operator_invalid"]


def test_search_is_refused_on_a_boolean() -> None:
    assert _codes({"search": True}) == ["ir.field.find_search_invalid"]


def test_equality_filters_are_accepted_on_a_boolean() -> None:
    assert _codes({"filter": ["equal", "not-equal"]}) == []
