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
                    "after": {"value": {"$ref": _prop("Code")}, "optional": True},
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
                    "after": "after",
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
                        {"name": "after", "value": {"$ref": _prop("Code")}},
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
                        for name in ("limit", "after")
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
    return raw


def test_a_keyset_query_over_a_composite_key_is_valid_and_planned_on_the_whole_key() -> None:
    raw = _raw()
    assert _codes(raw) == []
    ir = DryvIR.model_validate(raw)
    plan = persistence_plan(ir, "catalog.List", ir.operations["catalog.List"])
    assert plan.read is not None and plan.read.keyset is not None
    assert plan.read.keyset.after == "after"
    assert [(item.column.field, item.direction) for item in plan.read.order] == [
        ("region", "asc"),
        ("code", "asc"),
    ]
    assert plan.read.page is None


def test_a_keyset_query_over_a_single_key_column_is_valid() -> None:
    assert _codes(_fix_single_key(_raw())) == []


def test_a_cursor_parameter_must_be_an_optional_string() -> None:
    raw = _raw()
    raw["queries"]["catalog.Items"]["parameters"]["after"]["optional"] = False
    assert "ir.query.invalid" in _codes(raw)
    raw = _raw()
    raw["queries"]["catalog.Items"]["parameters"]["after"]["value"] = {"$ref": _prop("Limit")}
    assert "ir.query.invalid" in _codes(raw)


def test_a_keyset_follows_any_order_and_breaks_ties_with_the_primary_key() -> None:
    raw = _raw()
    raw["queries"]["catalog.Items"]["order"] = [
        {
            "column": {"field": {"$ref": "#/schemas/catalog.Item", "field": "state"}},
            "direction": "desc",
        }
    ]
    assert _codes(raw) == []
    ir = DryvIR.model_validate(raw)
    plan = persistence_plan(ir, "catalog.List", ir.operations["catalog.List"])
    assert plan.read is not None
    assert [(item.column.field, item.direction) for item in plan.read.order] == [
        ("state", "desc"),
        ("region", "asc"),
        ("code", "asc"),
    ]


def test_a_query_cannot_page_by_offset_and_by_keyset() -> None:
    raw = _raw()
    raw["queries"]["catalog.Items"]["page"] = {
        "limit": "limit",
        "offset": "after",
        "max_limit": 5,
    }
    with pytest.raises(ValidationError):
        DryvIR.model_validate(raw)


def test_a_constant_predicate_is_planned_as_a_constant_not_a_parameter() -> None:
    ir = DryvIR.model_validate(_raw())
    plan = persistence_plan(ir, "catalog.List", ir.operations["catalog.List"])
    assert plan.read is not None
    [predicate] = plan.read.where
    assert predicate.column is not None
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
    raw["queries"]["catalog.Items"]["where"][0]["operator"] = "starts-with"
    with pytest.raises(ValidationError):
        DryvIR.model_validate(raw)


def _offset_paged(order_fields: list[str]) -> dict[str, Any]:
    """The same read paged by offset, ordered by `order_fields`."""
    raw = _raw()
    query = raw["queries"]["catalog.Items"]
    del query["keyset"]
    for name in ("after",):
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


def test_a_default_page_size_is_planned_and_needs_an_optional_limit() -> None:
    raw = deepcopy(_raw())
    raw["queries"]["catalog.Items"]["keyset"]["default_limit"] = 20
    assert _codes(raw) != []
    raw["queries"]["catalog.Items"]["parameters"]["limit"]["optional"] = True
    assert _codes(raw) == []
    ir = DryvIR.model_validate(raw)
    plan = persistence_plan(ir, "catalog.List", ir.operations["catalog.List"])
    assert plan.read is not None and plan.read.keyset is not None
    assert plan.read.keyset.default_limit == 20
    raw["queries"]["catalog.Items"]["keyset"]["default_limit"] = 500
    with pytest.raises(ValidationError, match="cannot exceed"):
        DryvIR.model_validate(raw)


def _paged_by_number() -> dict[str, Any]:
    """The keyset read as a read paged by page number."""
    raw = deepcopy(_raw())
    query = raw["queries"]["catalog.Items"]
    del query["keyset"]
    query["parameters"] = {
        "page": {"value": {"$ref": _prop("Limit")}, "optional": True},
        "size": {"value": {"$ref": _prop("Limit")}, "optional": True},
    }
    query["order"] = [
        {
            "column": {"field": {"$ref": "#/schemas/catalog.Item", "field": name}},
            "direction": "asc",
        }
        for name in ("region", "code")
    ]
    query["pages"] = {"page": "page", "size": "size", "max_size": 100, "default_size": 20}
    operation = raw["operations"]["catalog.List"]
    operation["input"]["fields"] = [
        {"name": "page", "value": {"$ref": _prop("Limit")}},
        {"name": "size", "value": {"$ref": _prop("Limit")}},
    ]
    operation["query"]["parameters"] = {
        name: {
            "kind": "input",
            "port": {"$ref": "#/operations/catalog.List", "direction": "input", "field": name},
        }
        for name in ("page", "size")
    }
    return raw


def test_a_read_paged_by_page_number_is_valid_and_planned() -> None:
    raw = _paged_by_number()
    assert _codes(raw) == []
    ir = DryvIR.model_validate(raw)
    plan = persistence_plan(ir, "catalog.List", ir.operations["catalog.List"])
    assert plan.read is not None and plan.read.pages is not None
    assert (plan.read.pages.page, plan.read.pages.size, plan.read.pages.default_size) == (
        "page",
        "size",
        20,
    )
    assert plan.read.page is None and plan.read.keyset is None


def test_page_number_paging_is_exclusive_and_needs_two_integer_parameters() -> None:
    raw = _paged_by_number()
    raw["queries"]["catalog.Items"]["keyset"] = {"limit": "size", "after": "page", "max_limit": 5}
    with pytest.raises(ValidationError, match="not by several"):
        DryvIR.model_validate(raw)
    raw = _paged_by_number()
    raw["queries"]["catalog.Items"]["pages"]["size"] = "page"
    assert _codes(raw) != []
    raw = _paged_by_number()
    raw["queries"]["catalog.Items"]["parameters"]["size"]["optional"] = False
    assert _codes(raw) != []


def _dynamic() -> dict[str, Any]:
    raw = _paged_by_number()
    query = raw["queries"]["catalog.Items"]
    query["parameters"].update(
        {
            "sort": {"value": {"$ref": _prop("Code")}, "optional": True},
            "select": {"value": {"$ref": _prop("Code")}, "optional": True, "array": True},
        }
    )
    ref = {"$ref": "#/schemas/catalog.Item"}
    query["dynamic"] = {
        "sort": {"parameter": "sort", "fields": [{**ref, "field": "code"}]},
        "select": {"parameter": "select", "fields": [{**ref, "field": "code"}]},
    }
    operation = raw["operations"]["catalog.List"]
    operation["input"]["fields"] += [
        {"name": "sort", "value": {"$ref": _prop("Code")}, "optional": True},
        {"name": "select", "value": {"$ref": _prop("Code")}, "optional": True, "array": {}},
    ]
    for name in ("sort", "select"):
        operation["query"]["parameters"][name] = {
            "kind": "input",
            "port": {"$ref": "#/operations/catalog.List", "direction": "input", "field": name},
        }
    return raw


def test_a_read_may_let_the_caller_sort_and_select() -> None:
    raw = _dynamic()
    assert _codes(raw) == []
    ir = DryvIR.model_validate(raw)
    plan = persistence_plan(ir, "catalog.List", ir.operations["catalog.List"])
    assert plan.read is not None and plan.read.dynamic is not None
    assert plan.read.dynamic.sort is not None and plan.read.dynamic.sort.fields == ["code"]
    assert plan.read.dynamic.search is None


def test_dynamic_inputs_are_checked() -> None:
    raw = _dynamic()
    raw["queries"]["catalog.Items"]["dynamic"]["sort"]["fields"][0]["field"] = "live"
    assert _codes(raw) == []  # a boolean sorts
    raw = _dynamic()
    raw["queries"]["catalog.Items"]["parameters"]["sort"]["optional"] = False
    assert _codes(raw) != []
    raw = _dynamic()
    raw["queries"]["catalog.Items"]["dynamic"]["search"] = {
        "parameter": "sort",
        "fields": [{"$ref": "#/schemas/catalog.Item", "field": "code"}],
    }
    assert _codes(raw) != []
    raw = _dynamic()
    del raw["queries"]["catalog.Items"]["parameters"]["select"]["array"]
    assert _codes(raw) != []


def test_a_backend_needs_the_page_number_and_dynamic_capabilities() -> None:
    from dryv.engine.contracts.generation.packs.backends import BackendCapabilities
    from dryv.engine.modules.generation.persistence.capabilities import validate_backend_operation

    ir = DryvIR.model_validate(_dynamic())
    base = ["fields", "filters"]
    for missing, words in (("page numbers", base), ("caller-chosen", [*base, "page-numbers"])):
        plain = BackendCapabilities(backend="postgres", queries=words)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match=missing.split()[0]):
            validate_backend_operation(ir, "#/operations/catalog.List", plain)
    capable = BackendCapabilities(
        backend="postgres",
        queries=[*base, "page-numbers", "dynamic"],  # type: ignore[list-item]
    )
    validate_backend_operation(ir, "#/operations/catalog.List", capable)
