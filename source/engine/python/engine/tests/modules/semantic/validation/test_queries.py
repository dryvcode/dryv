from __future__ import annotations

import pytest

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.loading.parsing import _parse_ir_jsonl
from dryv.engine.modules.semantic.schemas import effective_fields
from dryv.engine.modules.semantic.serialization import serialize_ir_jsonl
from dryv.engine.modules.semantic.validation import validate_runtime_ir

_GROUP = {"$ref": "#/groups/reference"}
_CODE = "#/properties/primitives/reference.Code"


def _ir(*, invalid_column: bool = False, invalid_output: bool = False) -> DryvIR:
    scheme = {"$ref": "#/schemas/reference.Scheme"}
    row = {"$ref": "#/schemas/reference.SchemeRow"}
    query = {"$ref": "#/queries/reference.Schemes"}
    column = {"field": {**scheme, "field": "removed" if invalid_column else "code"}}
    return DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "query-test",
            "info": {"title": "Query test", "version": "1"},
            "groups": {"reference": {}},
            "properties": {
                "primitives": {
                    "reference.Code": {"group": _GROUP, "type": "string", "kind": "text"}
                }
            },
            "schemas": {
                "reference.Scheme": {
                    "group": _GROUP,
                    "fields": {"code": {"kind": "property", "$ref": _CODE}},
                    "facets": {"storage": {"name": "schemes", "primary_key": ["code"]}},
                },
                "reference.SchemeRow": {"group": _GROUP, "from_query": {"query": query}},
            },
            "queries": {
                "reference.Schemes": {
                    "most": 100,
                    "group": _GROUP,
                    "root": scheme,
                    "parameters": {"prefix": {"value": {"$ref": _CODE}}},
                    "where": [
                        {
                            "kind": "comparison",
                            "column": column,
                            "operator": "starts-with",
                            "parameter": "prefix",
                        }
                    ],
                    "select": {"schemeCode": {"kind": "field", "column": column}},
                    "cardinality": "many",
                }
            },
            "operations": {
                "reference.List": {
                    "group": _GROUP,
                    "input": {"fields": [{"name": "prefix", "value": {"$ref": _CODE}}]},
                    "output": {"value": row, **({} if invalid_output else {"array": {}})},
                    "query": {
                        "query": query,
                        "parameters": {
                            "prefix": {
                                "kind": "input",
                                "port": {
                                    "$ref": "#/operations/reference.List",
                                    "direction": "input",
                                    "field": "prefix",
                                },
                            }
                        },
                    },
                }
            },
        }
    )


def test_query_schema_and_operation_round_trip() -> None:
    ir = _ir()
    assert not validate_runtime_ir(ir).diagnostics
    fields = dict(effective_fields(ir, "reference.SchemeRow"))
    assert fields["schemeCode"].ref == _CODE
    assert DryvIR.model_validate(_parse_ir_jsonl(serialize_ir_jsonl(ir))) == ir


@pytest.mark.parametrize(
    ("invalid_column", "invalid_output", "code"),
    [(True, False, "ir.query.invalid"), (False, True, "ir.query.invalid_binding")],
)
def test_query_rejects_stale_fields_and_wrong_cardinality(
    invalid_column: bool, invalid_output: bool, code: str
) -> None:
    result = validate_runtime_ir(_ir(invalid_column=invalid_column, invalid_output=invalid_output))
    assert any(item.code == code for item in result.diagnostics)


def _related_ir(*, ordered: bool) -> tuple[DryvIR, str]:
    ir = _ir()
    raw = ir.model_dump(mode="json", by_alias=True, exclude_none=True)
    scheme = {"$ref": "#/schemas/reference.Scheme"}
    value = {"$ref": "#/schemas/reference.Value"}
    count = "#/properties/primitives/reference.Count"
    foreign_key = {**value, "field": "schemeCode"}
    path = [{"field": foreign_key, "direction": "reverse"}]
    value_code = {"field": {**value, "field": "code"}}
    raw["properties"]["primitives"]["reference.Count"] = {
        "group": _GROUP,
        "type": "number",
        "kind": "integer",
        "bits": 64,
        "range": {"min": 0},
    }
    raw["schemas"]["reference.Value"] = {
        "group": _GROUP,
        "fields": {
            "code": {"kind": "property", "$ref": _CODE},
            "schemeCode": {
                "kind": "property",
                "$ref": _CODE,
                "relation": {"target": {**scheme, "field": "code"}, "cardinality": "many-to-one"},
            },
        },
        "facets": {"storage": {"name": "values", "primary_key": ["code"]}},
    }
    raw["schemas"]["reference.SchemeValues"] = {
        "group": _GROUP,
        "from_query": {
            "query": {"$ref": "#/queries/reference.Schemes"},
            "selection_path": ["values"],
        },
    }
    raw["queries"]["reference.Schemes"]["select"].update(
        {
            "values": {
                "kind": "related",
                "path": path,
                "select": {"code": {"kind": "field", "column": value_code}},
                "order": [{"column": value_code, "direction": "asc"}] if ordered else [],
            },
            "valueCount": {"kind": "count", "path": path, "value": {"$ref": count}},
        }
    )
    return DryvIR.model_validate(raw), count


def test_related_query_derives_nested_collection_and_count() -> None:
    joined, count = _related_ir(ordered=True)
    diagnostics = validate_runtime_ir(joined).diagnostics
    assert not diagnostics
    fields = dict(effective_fields(joined, "reference.SchemeRow"))
    assert fields["values"].ref == "#/schemas/reference.SchemeValues"
    assert fields["values"].array is not None
    assert fields["values"].nullable is None
    assert fields["valueCount"].ref == count


def test_unordered_related_selection_names_the_selection_and_key() -> None:
    joined, _ = _related_ir(ordered=False)
    messages = [item.message for item in validate_runtime_ir(joined).diagnostics]
    assert any(
        "related selection 'values'" in message
        and "schema reference.Value" in message
        and "primary key (code)" in message
        for message in messages
    )


def test_query_bound_output_error_names_operation_and_query() -> None:
    messages = [item.message for item in validate_runtime_ir(_ir(invalid_output=True)).diagnostics]
    assert any(
        "reference.List" in message and "reference.Schemes" in message and "an array" in message
        for message in messages
    ), messages


def _live_lookup_ir(*, restrict_to_live: bool) -> DryvIR:
    """A zero-or-one lookup by a name that is unique only among live (not deleted) rows."""
    raw = _ir().model_dump(mode="json", by_alias=True, exclude_none=True)
    scheme = {"$ref": "#/schemas/reference.Scheme"}
    raw["expressions"] = {
        "reference.Live": {
            "group": _GROUP,
            "value": {
                "operator": "equal",
                "left": {"context": "value", "path": ["deletedAt"]},
                "right": {"value": None},
            },
        }
    }
    raw["schemas"]["reference.Scheme"]["fields"].update(
        {
            "name": {"kind": "property", "$ref": _CODE},
            "deletedAt": {"kind": "property", "$ref": _CODE, "nullable": True},
        }
    )
    raw["schemas"]["reference.Scheme"]["facets"]["storage"]["indexes"] = [
        {"fields": ["name"], "unique": True, "where": {"$ref": "#/expressions/reference.Live"}}
    ]
    name = {"field": {**scheme, "field": "name"}}
    live = {"field": {**scheme, "field": "deletedAt"}}
    where: list[dict[str, object]] = [
        {"kind": "comparison", "column": name, "operator": "equal", "parameter": "name"}
    ]
    if restrict_to_live:
        where.append({"kind": "null", "column": live, "is_null": True})
    raw["queries"]["reference.ByName"] = {
        "group": _GROUP,
        "root": scheme,
        "parameters": {"name": {"value": {"$ref": _CODE}}},
        "where": where,
        "select": {"schemeCode": {"kind": "field", "column": name}},
        "cardinality": "zero-or-one",
    }
    return DryvIR.model_validate(raw)


def _by_name_messages(ir: DryvIR) -> list[str]:
    return [
        item.message
        for item in validate_runtime_ir(ir).diagnostics
        if "ByName" in (item.path or "")
    ]


def test_zero_or_one_accepts_a_partial_unique_key_when_the_query_restricts_to_live_rows() -> None:
    assert not _by_name_messages(_live_lookup_ir(restrict_to_live=True))


def test_zero_or_one_rejects_a_partial_unique_key_when_the_query_does_not_restrict() -> None:
    assert any(
        "unique key" in message
        for message in _by_name_messages(_live_lookup_ir(restrict_to_live=False))
    )


@pytest.mark.parametrize(
    "parameter",
    [{"absent": "skip"}, {"optional": True, "absent": "empty"}],
)
def test_absent_needs_an_optional_filter_and_empty_a_nullable_column(
    parameter: dict[str, object],
) -> None:
    data = _ir().model_dump(mode="json", by_alias=True, exclude_none=True)
    data["queries"]["reference.Schemes"]["parameters"]["prefix"].update(parameter)

    result = validate_runtime_ir(DryvIR.model_validate(data))

    assert "ir.query.invalid" in {item.code for item in result.diagnostics}


def _list_ir(*, operator: str, parameter_array: bool, input_array: bool) -> DryvIR:
    raw = _ir().model_dump(mode="json", by_alias=True, exclude_none=True)
    query = raw["queries"]["reference.Schemes"]
    query["where"][0]["operator"] = operator
    if parameter_array:
        query["parameters"]["prefix"]["array"] = True
    # A list reaches the operation through a schema input; inline inputs hold single values.
    raw["schemas"]["reference.Filter"] = {
        "group": _GROUP,
        "fields": {
            "prefix": {"kind": "property", "$ref": _CODE, **({"array": {}} if input_array else {})}
        },
    }
    raw["operations"]["reference.List"]["input"] = {
        "schema": {"$ref": "#/schemas/reference.Filter"}
    }
    return DryvIR.model_validate(raw)


def test_a_list_operator_takes_a_list_parameter_and_a_list_input() -> None:
    for operator in ("in", "not-in"):
        ir = _list_ir(operator=operator, parameter_array=True, input_array=True)
        assert not validate_runtime_ir(ir).diagnostics


@pytest.mark.parametrize(
    ("operator", "parameter_array", "input_array"),
    [
        ("in", False, False),
        ("equal", True, True),
        ("in", True, False),
        ("equal", False, True),
    ],
)
def test_a_list_exactly_when_the_operator_takes_one(
    operator: str, parameter_array: bool, input_array: bool
) -> None:
    ir = _list_ir(operator=operator, parameter_array=parameter_array, input_array=input_array)
    assert validate_runtime_ir(ir).diagnostics
