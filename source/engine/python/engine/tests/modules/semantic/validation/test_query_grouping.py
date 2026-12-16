"""Grouped and distinct reads."""

from __future__ import annotations

from typing import Any

from dryv.engine.contracts.generation.packs.backends import BackendCapabilities
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.persistence.capabilities import validate_backend_operation
from dryv.engine.modules.generation.persistence.planning import persistence_plan
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from .test_queries import _related_ir

_COUNT = "#/properties/primitives/reference.Count"
_SCHEME = {"$ref": "#/schemas/reference.Scheme"}
_CODE = {"path": [], "field": {**_SCHEME, "field": "code"}}


def _raw() -> dict[str, Any]:
    joined, _ = _related_ir(ordered=True)
    raw = joined.model_dump(mode="json", by_alias=True, exclude_none=True)
    del raw["schemas"]["reference.SchemeValues"]
    raw["queries"]["reference.Schemes"]["where"] = []
    raw["queries"]["reference.Schemes"]["select"] = {
        "code": {"kind": "field", "column": _CODE},
    }
    return raw


def _grouped() -> dict[str, Any]:
    raw = _raw()
    query = raw["queries"]["reference.Schemes"]
    query["group_by"] = [_CODE]
    query["select"]["rows"] = {"kind": "count", "path": [], "value": {"$ref": _COUNT}}
    return raw


def _codes(raw: dict[str, Any]) -> list[str]:
    return [item.code for item in validate_runtime_ir(DryvIR.model_validate(raw)).diagnostics]


def test_a_grouped_read_selects_its_group_fields_and_summaries() -> None:
    raw = _grouped()
    assert _codes(raw) == []
    ir = DryvIR.model_validate(raw)
    plan = persistence_plan(ir, "reference.List", ir.operations["reference.List"])
    assert plan.read is not None
    assert [column.field for column in plan.read.group_by] == ["code"]
    assert {item.name: item.kind for item in plan.read.select} == {"code": "field", "rows": "count"}
    assert plan.read.select[1].path == []


def test_a_summary_without_group_by_is_refused() -> None:
    raw = _grouped()
    del raw["queries"]["reference.Schemes"]["group_by"]
    assert "ir.query.invalid" in _codes(raw)


def test_a_grouped_read_cannot_select_a_field_it_does_not_group_by() -> None:
    raw = _grouped()
    raw["queries"]["reference.Schemes"]["select"]["title"] = {
        "kind": "field",
        "column": {"path": [], "field": {**_SCHEME, "field": "title"}},
    }
    assert "ir.query.invalid" in _codes(raw)


def test_distinct_selects_plain_fields_and_is_planned() -> None:
    raw = _raw()
    raw["queries"]["reference.Schemes"]["distinct"] = True
    assert _codes(raw) == []
    ir = DryvIR.model_validate(raw)
    plan = persistence_plan(ir, "reference.List", ir.operations["reference.List"])
    assert plan.read is not None and plan.read.distinct is True


def test_distinct_and_group_by_do_not_combine() -> None:
    raw = _grouped()
    raw["queries"]["reference.Schemes"]["distinct"] = True
    assert "ir.query.invalid" in _codes(raw)


def test_a_backend_needs_the_grouping_and_distinct_capabilities() -> None:
    grouped = DryvIR.model_validate(_grouped())
    plain = BackendCapabilities(backend="postgres", queries=["fields", "counts"])
    try:
        validate_backend_operation(grouped, "#/operations/reference.List", plain)
    except ValueError as error:
        assert "grouped reads" in str(error)
    else:
        raise AssertionError("a backend without grouping must refuse a grouped read")
    capable = BackendCapabilities(backend="postgres", queries=["fields", "counts", "grouping"])
    validate_backend_operation(grouped, "#/operations/reference.List", capable)
