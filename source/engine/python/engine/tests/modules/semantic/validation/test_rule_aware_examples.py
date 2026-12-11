"""Schema examples respect the schema's invariants, and a valid example can be derived."""

from __future__ import annotations

from typing import Any

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.examples import derive_example, invariant_violations
from dryv.engine.modules.semantic.validation import validate_runtime_ir

_G = {"$ref": "#/groups/ranges"}


def _field(name: str, optional: bool = False, nullable: bool = False) -> dict[str, Any]:
    field: dict[str, Any] = {"kind": "property", "$ref": f"#/properties/primitives/ranges.{name}"}
    if optional:
        field["optional"] = True
    if nullable:
        field["nullable"] = True
    return field


def _path(field: str) -> dict[str, Any]:
    return {"context": "value", "path": [field]}


def _raw() -> dict[str, Any]:
    return {
        "version": "dryv.ir/v1alpha1",
        "key": "examples",
        "info": {"title": "Examples", "version": "1"},
        "groups": {"ranges": {}},
        "properties": {
            "primitives": {
                # The lowest example is listed last on purpose: a naive builder picks 9 for `low`.
                "ranges.Low": {"group": _G, "type": "number", "kind": "integer", "examples": [9]},
                "ranges.High": {"group": _G, "type": "number", "kind": "integer", "examples": [3]},
                "ranges.Key": {"group": _G, "type": "string", "kind": "text", "examples": ["k"]},
            }
        },
        "expressions": {
            "ranges.Ordered": {
                "group": _G,
                "value": {
                    "operator": "less-than-or-equal",
                    "left": _path("low"),
                    "right": _path("high"),
                },
            },
            "ranges.AtMostOneKey": {
                "group": _G,
                "value": {
                    "operator": "or",
                    "values": [
                        {"operator": "equal", "left": _path("byId"), "right": {"value": None}},
                        {"operator": "equal", "left": _path("byName"), "right": {"value": None}},
                    ],
                },
            },
        },
        "schemas": {
            "ranges.Span": {
                "group": _G,
                "fields": {
                    "low": _field("Low"),
                    "high": _field("High"),
                    "byId": _field("Key", nullable=True),
                    "byName": _field("Key", nullable=True),
                },
                "invariants": [
                    {"name": "ordered", "rule": {"$ref": "#/expressions/ranges.Ordered"}},
                    {"name": "atMostOneKey", "rule": {"$ref": "#/expressions/ranges.AtMostOneKey"}},
                ],
            }
        },
    }


def _codes(raw: dict[str, Any]) -> list[str]:
    result = validate_runtime_ir(DryvIR.model_validate(raw))
    return [item.code for item in result.diagnostics if item.severity == "error"]


def test_an_authored_example_that_breaks_an_invariant_is_an_error() -> None:
    raw = _raw()
    raw["schemas"]["ranges.Span"]["examples"] = [
        {"low": 5, "high": 1, "byId": None, "byName": None}
    ]
    assert "ir.example.invariant_violated" in _codes(raw)
    raw["schemas"]["ranges.Span"]["examples"] = [{"low": 1, "high": 5, "byId": "a", "byName": "b"}]
    assert "ir.example.invariant_violated" in _codes(raw)  # both keys set
    raw["schemas"]["ranges.Span"]["examples"] = [{"low": 1, "high": 5, "byId": "a", "byName": None}]
    assert _codes(raw) == []


def test_violations_name_the_broken_invariants() -> None:
    ir = DryvIR.model_validate(_raw())
    assert invariant_violations(ir, "ranges.Span", {"low": 9, "high": 3}) == ["ordered"]
    assert invariant_violations(ir, "ranges.Span", {"low": 1, "high": 3}) == []
    both = {"low": 1, "high": 3, "byId": "a", "byName": "b"}
    assert invariant_violations(ir, "ranges.Span", both) == ["atMostOneKey"]


def test_a_derived_example_swaps_an_ordered_pair_and_keeps_nullable_keys_out() -> None:
    ir = DryvIR.model_validate(_raw())
    example = derive_example(ir, "ranges.Span")
    assert example == {"low": 3, "high": 9}  # the property examples 9 and 3, put in order
    assert invariant_violations(ir, "ranges.Span", example) == []


def test_the_first_valid_authored_example_is_used_and_a_schema_with_no_source_has_none() -> None:
    raw = _raw()
    raw["schemas"]["ranges.Span"]["examples"] = [{"low": 2, "high": 4, "byId": "x", "byName": None}]
    assert derive_example(DryvIR.model_validate(raw), "ranges.Span") == {
        "low": 2,
        "high": 4,
        "byId": "x",
        "byName": None,
    }
    raw = _raw()
    # A property with no example and no safe witness (a jwt has none) leaves the schema without one.
    raw["properties"]["primitives"]["ranges.High"] = {
        "group": _G,
        "type": "string",
        "kind": "format",
        "format": "jwt",
    }
    assert derive_example(DryvIR.model_validate(raw), "ranges.Span") is None
