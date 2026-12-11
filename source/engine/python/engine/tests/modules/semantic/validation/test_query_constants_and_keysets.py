"""Constant predicates (a read pinned to a value) and keyset paging on the whole primary key."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.persistence.planning import persistence_plan
from dryv.engine.modules.semantic.validation import validate_runtime_ir

_G = {"$ref": "#/groups/catalog"}


def _prop(name: str) -> str:
    return f"#/properties/primitives/catalog.{name}"


def _raw(*, composite_key: bool = True) -> dict[str, Any]:
    scheme = {"$ref": "#/schemas/catalog.Item"}
    row = {"$ref": "#/schemas/catalog.ItemRow"}
    query = {"$ref": "#/queries/catalog.Items"}
    column = {"field": {**scheme, "field": "code"}}
    return {
        "version": "dryv.ir/v1alpha1",
        "key": "query-paging",
        "info": {"title": "Query paging", "version": "1"},
        "groups": {"catalog": {}},
        "properties": {
            "primitives": {
                "catalog.Code": {"group": _G, "type": "string", "kind": "text"},
                "catalog.Region": {"group": _G, "type": "string", "kind": "text"},
                "catalog.State": {"group": _G, "type": "string", "kind": "text"},
                "catalog.Limit": {"group": _G, "type": "number", "kind": "integer"},
                "catalog.Live": {"group": _G, "type": "boolean"},
            }
        },
        "schemas": {
            "catalog.Item": {
                "group": _G,
                "fields": {
                    "code": {"kind": "property", "$ref": _prop("Code")},
                    "region": {"kind": "property", "$ref": _prop("Region")},
                    "state": {"kind": "property", "$ref": _prop("State")},
                    "live": {"kind": "property", "$ref": _prop("Live")},
                },
                "facets": {
                    "storage": {
                        "name": "items",
                        "primary_key": ["region", "code"] if composite_key else ["code"],
                    }
                },
            },
            "catalog.ItemRow": {"group": _G, "from_query": {"query": query}},
        },
        "queries": {
            "catalog.Items": {
                "group": _G,
                "root": scheme,
                "parameters": {
                    "limit": {"value": {"$ref": _prop("Limit")}},
                    "afterRegion": {"value": {"$ref": _prop("Region")}, "optional": True},
                    "afterCode": {"value": {"$ref": _prop("Code")}, "optional": True},
                },
                "where": [
                    {
                        "kind": "comparison",
                        "column": {"field": {**scheme, "field": "state"}},
                        "operator": "equal",
                        "constant": "published",
                    }
                ],
                "select": {"code": {"kind": "field", "column": column}},
                "cardinality": "many",
                "keyset": {
                    "limit": "limit",
                    "after": ["afterRegion", "afterCode"] if composite_key else ["afterCode"],
                    "max_limit": 100,
                },
            }
        },
        "operations": {
            "catalog.List": {
                "group": _G,
                "input": {
                    "fields": [
                        {"name": "limit", "value": {"$ref": _prop("Limit")}},
                        {"name": "afterRegion", "value": {"$ref": _prop("Region")}},
                        {"name": "afterCode", "value": {"$ref": _prop("Code")}},
                    ]
                },
                "output": {"value": row, "array": {}},
                "query": {
                    "query": query,
                    "parameters": {
                        name: {
                            "kind": "input",
                            "port": {
                                "$ref": "#/operations/catalog.List",
                                "direction": "input",
                                "field": name,
                            },
                        }
                        for name in ("limit", "afterRegion", "afterCode")
                    },
                },
            }
        },
    }


def _codes(raw: dict[str, Any]) -> list[str]:
    return [item.code for item in validate_runtime_ir(DryvIR.model_validate(raw)).diagnostics]


def _fix_single_key(raw: dict[str, Any]) -> dict[str, Any]:
    """The same query over a one-column key."""
    raw = deepcopy(raw)
    raw["schemas"]["catalog.Item"]["facets"]["storage"]["primary_key"] = ["code"]
    raw["queries"]["catalog.Items"]["keyset"]["after"] = ["afterCode"]
    del raw["queries"]["catalog.Items"]["parameters"]["afterRegion"]
    del raw["operations"]["catalog.List"]["query"]["parameters"]["afterRegion"]
    raw["operations"]["catalog.List"]["input"]["fields"].pop(1)
    return raw


def test_a_keyset_query_over_a_composite_key_is_valid_and_planned_on_the_whole_key() -> None:
    raw = _raw()
    assert _codes(raw) == []
    ir = DryvIR.model_validate(raw)
    plan = persistence_plan(ir, "catalog.List", ir.operations["catalog.List"])
    assert plan.read is not None and plan.read.keyset is not None
    assert plan.read.keyset.key == ["region", "code"]
    assert plan.read.keyset.after == ["afterRegion", "afterCode"]
    assert [(item.column.field, item.direction) for item in plan.read.order] == [
        ("region", "asc"),
        ("code", "asc"),
    ]
    assert plan.read.page is None


def test_a_keyset_query_over_a_single_key_column_is_valid() -> None:
    assert _codes(_fix_single_key(_raw())) == []


def test_a_keyset_needs_one_cursor_parameter_per_key_column() -> None:
    raw = _raw()
    raw["queries"]["catalog.Items"]["keyset"]["after"] = ["afterCode"]
    assert "ir.query.invalid" in _codes(raw)


def test_a_cursor_parameter_must_be_optional_and_of_the_key_column_type() -> None:
    raw = _raw()
    raw["queries"]["catalog.Items"]["parameters"]["afterCode"]["optional"] = False
    assert "ir.query.invalid" in _codes(raw)
    raw = _raw()
    raw["queries"]["catalog.Items"]["parameters"]["afterCode"]["value"] = {"$ref": _prop("State")}
    assert "ir.query.invalid" in _codes(raw)


def test_a_keyset_order_must_be_the_whole_key_ascending_or_absent() -> None:
    raw = _raw()
    item = {"field": {"$ref": "#/schemas/catalog.Item"}}
    raw["queries"]["catalog.Items"]["order"] = [
        {"column": {"field": {**item["field"], "field": "code"}}, "direction": "asc"}
    ]
    assert "ir.query.invalid" in _codes(raw)  # the key is (region, code): code alone is not it
    raw["queries"]["catalog.Items"]["order"] = [
        {"column": {"field": {**item["field"], "field": "region"}}, "direction": "asc"},
        {"column": {"field": {**item["field"], "field": "code"}}, "direction": "desc"},
    ]
    assert "ir.query.invalid" in _codes(raw)
    raw["queries"]["catalog.Items"]["order"][1]["direction"] = "asc"
    assert _codes(raw) == []


def test_a_query_cannot_page_by_offset_and_by_keyset() -> None:
    raw = _raw()
    raw["queries"]["catalog.Items"]["page"] = {
        "limit": "limit",
        "offset": "afterCode",
        "max_limit": 5,
    }
    with pytest.raises(ValidationError):
        DryvIR.model_validate(raw)


def test_a_constant_predicate_is_planned_as_a_constant_not_a_parameter() -> None:
    ir = DryvIR.model_validate(_raw())
    plan = persistence_plan(ir, "catalog.List", ir.operations["catalog.List"])
    assert plan.read is not None
    [predicate] = plan.read.where
    assert (predicate.column.field, predicate.operator) == ("state", "equal")
    assert predicate.model_dump(mode="json")["constant"] == "published"
    assert predicate.parameter is None


def test_a_constant_must_fit_the_column_property() -> None:
    raw = _raw()
    raw["queries"]["catalog.Items"]["where"][0]["constant"] = 7
    assert "ir.query.invalid" in _codes(raw)
    raw["queries"]["catalog.Items"]["where"][0]["column"] = {
        "field": {"$ref": "#/schemas/catalog.Item", "field": "live"}
    }
    raw["queries"]["catalog.Items"]["where"][0]["constant"] = True
    assert _codes(raw) == []


def test_a_comparison_names_exactly_one_of_parameter_and_constant() -> None:
    raw = _raw()
    raw["queries"]["catalog.Items"]["where"][0]["parameter"] = "limit"
    with pytest.raises(ValidationError):
        DryvIR.model_validate(raw)
    raw = _raw()
    del raw["queries"]["catalog.Items"]["where"][0]["constant"]
    with pytest.raises(ValidationError):
        DryvIR.model_validate(raw)
    raw = _raw()
    raw["queries"]["catalog.Items"]["where"][0]["operator"] = "prefix"
    with pytest.raises(ValidationError):
        DryvIR.model_validate(raw)


def _offset_paged(order_fields: list[str]) -> dict[str, Any]:
    """The same read paged by offset, ordered by `order_fields`."""
    raw = _raw()
    query = raw["queries"]["catalog.Items"]
    del query["keyset"]
    for name in ("afterRegion", "afterCode"):
        del query["parameters"][name]
        del raw["operations"]["catalog.List"]["query"]["parameters"][name]
    raw["operations"]["catalog.List"]["input"]["fields"] = [
        {"name": "limit", "value": {"$ref": _prop("Limit")}},
        {"name": "offset", "value": {"$ref": _prop("Limit")}},
    ]
    query["parameters"]["offset"] = {"value": {"$ref": _prop("Limit")}}
    raw["operations"]["catalog.List"]["query"]["parameters"]["offset"] = {
        "kind": "input",
        "port": {
            "$ref": "#/operations/catalog.List",
            "direction": "input",
            "field": "offset",
        },
    }
    query["page"] = {"limit": "limit", "offset": "offset", "max_limit": 50}
    query["order"] = [
        {
            "column": {"field": {"$ref": "#/schemas/catalog.Item", "field": name}},
            "direction": "asc",
        }
        for name in order_fields
    ]
    return raw


def test_an_offset_paged_read_must_order_by_the_whole_composite_key() -> None:
    assert "ir.query.invalid" in _codes(_offset_paged(["code"]))  # the key is (region, code)
    assert "ir.query.invalid" in _codes(_offset_paged(["region"]))
    assert _codes(_offset_paged(["code", "region"])) == []


def test_a_zero_or_one_read_needs_equality_on_every_column_of_a_composite_key() -> None:
    raw = _offset_paged(["region", "code"])
    query = raw["queries"]["catalog.Items"]
    del query["page"], query["order"]
    query["cardinality"] = "zero-or-one"
    raw["operations"]["catalog.List"]["output"] = {
        "value": raw["operations"]["catalog.List"]["output"]["value"]
    }
    query["parameters"]["code"] = {"value": {"$ref": _prop("Code")}}
    query["where"] = [
        {
            "kind": "comparison",
            "column": {"field": {"$ref": "#/schemas/catalog.Item", "field": "code"}},
            "operator": "equal",
            "parameter": "code",
        }
    ]
    codes = _codes(raw)
    assert "ir.query.invalid" in codes  # code alone is not a unique key
    query["parameters"]["region"] = {"value": {"$ref": _prop("Region")}}
    query["where"].append(
        {
            "kind": "comparison",
            "column": {"field": {"$ref": "#/schemas/catalog.Item", "field": "region"}},
            "operator": "equal",
            "parameter": "region",
        }
    )
    assert "ir.query.invalid" not in _codes(raw)
