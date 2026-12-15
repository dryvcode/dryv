"""Full-text matches and facets must stay within a single authorized, pageable read."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.migrations import storage_snapshot
from dryv.engine.modules.generation.persistence.planning import persistence_plan
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from .test_query_constants_and_keysets import _G, _codes, _prop, _raw


def _search() -> dict[str, Any]:
    raw = _raw()
    query = raw["queries"]["catalog.Items"]
    operation = raw["operations"]["catalog.List"]
    raw["properties"]["enums"] = {
        "catalog.Sort": {
            "group": _G,
            "values": {"Rank": {"value": "rank"}, "Title": {"value": "title"}},
        }
    }
    for name, ref in (("text", _prop("Code")), ("sort", "#/properties/enums/catalog.Sort")):
        query["parameters"][name] = {"value": {"$ref": ref}}
        operation["input"]["fields"].append({"name": name, "value": {"$ref": ref}})
        operation["query"]["parameters"][name] = {
            "kind": "input",
            "port": {"$ref": "#/operations/catalog.List", "direction": "input", "field": name},
        }
    code = {"$ref": "#/schemas/catalog.Item", "field": "code"}
    query["full_text"] = {
        "parameter": "text",
        "fields": [code],
        "facets": {"areas": {**code, "field": "region"}},
        "sort": "sort",
        "orders": {"rank": "relevance", "title": {"column": {"field": code}, "direction": "asc"}},
    }
    raw["schemas"].update(
        {
            "catalog.Bucket": {
                "group": _G,
                "fields": {
                    "value": {"kind": "property", "$ref": _prop("Region")},
                    "count": {"kind": "property", "$ref": _prop("Limit")},
                },
            },
            "catalog.Facets": {
                "group": _G,
                "fields": {
                    "areas": {"kind": "schema", "$ref": "#/schemas/catalog.Bucket", "array": {}},
                },
            },
            "catalog.Page": {
                "group": _G,
                "fields": {
                    "items": {"kind": "schema", "$ref": "#/schemas/catalog.ItemRow", "array": {}},
                    "counts": {"kind": "schema", "$ref": "#/schemas/catalog.Facets"},
                    "after": {"kind": "property", "$ref": _prop("Code"), "optional": True},
                },
            },
        }
    )
    operation["output"] = {"value": {"$ref": "#/schemas/catalog.Page"}}
    operation["query"]["envelope"] = {"items": "rows", "counts": "facets", "after": "next"}
    return raw


def test_ranked_read_preserves_eligibility_order_and_facet_mapping() -> None:
    raw = _search()
    raw["operations"]["catalog.List"]["input"]["fields"][1]["optional"] = True
    ir = DryvIR.model_validate(raw)
    assert not validate_runtime_ir(ir).diagnostics
    plan = persistence_plan(ir, "catalog.List", ir.operations["catalog.List"])
    assert {field.name for field in plan.input_fields if field.optional} == {"after"}
    read = plan.read
    assert read and read.full_text
    assert read.where[0].model_dump(mode="json")["constant"] == "published"
    assert read.full_text.fields == ["code"]
    assert read.full_text.facets == {"areas": "region"}
    assert read.full_text.orders["title"].field == "code"
    assert read.full_text.orders["rank"].kind == "relevance"
    assert [item.column.field for item in read.order] == ["region", "code"]


def test_identical_searches_share_one_index_per_store() -> None:
    raw = _search()
    raw["stores"] = {"main": {}, "other": {}}
    raw["schemas"]["catalog.Item"]["role"] = "entity"
    raw["schemas"]["catalog.Item"]["facets"]["storage"].update(
        {"store": {"$ref": "#/stores/main"}, "namespace": "catalog"}
    )
    raw["queries"]["catalog.More"] = raw["queries"]["catalog.Items"]
    ir = DryvIR.model_validate(raw)
    snapshot = storage_snapshot(ir, "main")
    assert not snapshot.unsupported
    [table] = snapshot.tables
    [index] = table.indexes
    assert index.full_text and index.columns == ["code"] and not index.unique
    assert not storage_snapshot(ir, "other").tables


@pytest.mark.parametrize("field", ["missing", "live"])
def test_searchable_columns_are_stored_text(field: str) -> None:
    raw = _search()
    raw["queries"]["catalog.Items"]["full_text"]["fields"] = [
        {"$ref": "#/schemas/catalog.Item", "field": field}
    ]
    assert "ir.query.invalid" in _codes(raw)


def test_empty_and_repeated_search_fields_are_rejected() -> None:
    raw = _search()
    fields = raw["queries"]["catalog.Items"]["full_text"]["fields"]
    fields.extend(fields[:])
    assert "ir.query.invalid" in _codes(raw)
    fields.clear()
    with pytest.raises(ValidationError):
        DryvIR.model_validate(raw)


@pytest.mark.parametrize(
    "change", ["missing", "unknown", "optional", "duplicate", "reuse", "wrong"]
)
def test_unambiguous_search_orders(change: str) -> None:
    raw = _search()
    query = raw["queries"]["catalog.Items"]
    search = query["full_text"]
    if change == "missing":
        del search["orders"]["title"]
    elif change == "unknown":
        search["orders"]["other"] = "relevance"
    elif change == "optional":
        query["parameters"]["sort"]["optional"] = True
    elif change == "duplicate":
        query["order"] = [search["orders"]["title"]]
    elif change == "reuse":
        search["parameter"] = "after"
    else:
        search["parameter"] = "limit"
    assert "ir.query.invalid" in _codes(raw)


@pytest.mark.parametrize("field", ["count", "value"])
def test_counts_and_bucket_values_are_typed(field: str) -> None:
    raw = _search()
    raw["schemas"]["catalog.Bucket"]["fields"][field]["$ref"] = _prop("Code")
    assert any(
        "facet" in error.message
        for error in validate_runtime_ir(DryvIR.model_validate(raw)).diagnostics
    )


@pytest.mark.parametrize("field", ["region", "code"])
def test_hidden_columns_cannot_leak_through_matching_counts_or_cursors(field: str) -> None:
    raw = _search()
    target = raw["schemas"]["catalog.Item"]["fields"][field]
    target["sensitive"] = True
    assert "ir.query.invalid" in _codes(raw)
    del target["sensitive"]
    raw["policies"] = {"catalog.Staff": {"group": _G, "custom": True}}
    policy = {"$ref": "#/policies/catalog.Staff"}
    target["policy"] = {"read": policy}
    assert any(
        "read policy" in error.message
        for error in validate_runtime_ir(DryvIR.model_validate(raw)).diagnostics
    )
    raw["operations"]["catalog.List"]["access"] = {"policies": [policy]}
    assert not _codes(raw)


def test_optional_inline_inputs_cannot_skip_a_required_sort() -> None:
    raw = _search()
    raw["operations"]["catalog.List"]["input"]["fields"][-1]["optional"] = True
    assert any(
        "incompatible input usage" in error.message
        for error in validate_runtime_ir(DryvIR.model_validate(raw)).diagnostics
    )
