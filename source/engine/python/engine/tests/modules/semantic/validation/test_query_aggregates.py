"""Aggregate and exists selections over a related collection."""

from __future__ import annotations

from typing import Any

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.persistence.planning import persistence_plan
from dryv.engine.modules.semantic.schemas import effective_fields
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from .test_queries import _GROUP, _related_ir

_COUNT = "#/properties/primitives/reference.Count"
_FLAG = "#/properties/primitives/reference.Flag"
_VALUE = {"$ref": "#/schemas/reference.Value"}


def _raw(**selections: dict[str, Any]) -> dict[str, Any]:
    joined, _ = _related_ir(ordered=True)
    raw = joined.model_dump(mode="json", by_alias=True, exclude_none=True)
    raw["properties"]["primitives"]["reference.Flag"] = {"group": _GROUP, "type": "boolean"}
    raw["schemas"]["reference.Value"]["fields"]["weight"] = {"kind": "property", "$ref": _COUNT}
    path = [{"field": {**_VALUE, "field": "schemeCode"}, "direction": "reverse"}]
    for name, selection in selections.items():
        raw["queries"]["reference.Schemes"]["select"][name] = {"path": path, **selection}
    return raw


def _codes(raw: dict[str, Any]) -> list[str]:
    return [item.code for item in validate_runtime_ir(DryvIR.model_validate(raw)).diagnostics]


def test_aggregates_and_exists_validate_and_derive_output_fields() -> None:
    raw = _raw(
        heaviest={
            "kind": "aggregate",
            "function": "max",
            "field": {**_VALUE, "field": "code"},
            "value": {"$ref": "#/properties/primitives/reference.Code"},
        },
        total={
            "kind": "aggregate",
            "function": "sum",
            "field": {**_VALUE, "field": "weight"},
            "value": {"$ref": _COUNT},
        },
        any_values={"kind": "exists", "value": {"$ref": _FLAG}},
    )
    assert _codes(raw) == []
    ir = DryvIR.model_validate(raw)
    fields = dict(effective_fields(ir, "reference.SchemeRow"))
    assert fields["total"].ref == _COUNT and fields["total"].nullable is True
    assert fields["any_values"].ref == _FLAG and fields["any_values"].nullable is None


def test_sum_needs_a_number_field_and_exists_a_boolean_property() -> None:
    text_sum = _raw(
        total={
            "kind": "aggregate",
            "function": "sum",
            "field": {**_VALUE, "field": "code"},
            "value": {"$ref": _COUNT},
        }
    )
    assert "ir.query.invalid" in _codes(text_sum)
    number_exists = _raw(found={"kind": "exists", "value": {"$ref": _COUNT}})
    assert "ir.query.invalid" in _codes(number_exists)
    wrong_min = _raw(
        low={
            "kind": "aggregate",
            "function": "min",
            "field": {**_VALUE, "field": "weight"},
            "value": {"$ref": "#/properties/primitives/reference.Code"},
        }
    )
    assert "ir.query.invalid" in _codes(wrong_min)


def test_the_plan_names_the_function_and_the_aggregated_field() -> None:
    raw = _raw(
        total={
            "kind": "aggregate",
            "function": "average",
            "field": {**_VALUE, "field": "weight"},
            "value": {"$ref": _COUNT},
        },
        any_values={"kind": "exists", "value": {"$ref": _FLAG}},
    )
    ir = DryvIR.model_validate(raw)
    plan = persistence_plan(ir, "reference.List", ir.operations["reference.List"])
    assert plan.read is not None
    selections = {item.name: item for item in plan.read.select}
    assert (selections["total"].kind, selections["total"].function) == ("aggregate", "average")
    assert selections["total"].target_field == "weight"
    assert selections["any_values"].kind == "exists"
