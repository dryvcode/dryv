from __future__ import annotations

from typing import Any

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def _base() -> dict[str, Any]:
    return {
        "version": "dryv.ir/v1alpha1",
        "key": "alidantech-regressions",
        "info": {"title": "Alidantech regressions", "version": "1"},
        "groups": {"shared": {}},
        "properties": {
            "primitives": {
                "shared.Id": {
                    "group": {"$ref": "#/groups/shared"},
                    "type": "string",
                    "kind": "format",
                    "format": "uuid",
                }
            },
            "enums": {
                "shared.Role": {
                    "group": {"$ref": "#/groups/shared"},
                    "values": {"admin": {"value": "admin"}, "user": {"value": "user"}},
                }
            },
        },
        "schemas": {
            "shared.Parent": {
                "group": {"$ref": "#/groups/shared"},
                "fields": {"id": {"kind": "property", "$ref": "#/properties/primitives/shared.Id"}},
            },
            "shared.Child": {
                "group": {"$ref": "#/groups/shared"},
                "fields": {
                    "parentId": {
                        "kind": "property",
                        "$ref": "#/properties/primitives/shared.Id",
                        "optional": True,
                        "nullable": True,
                        "relation": {
                            "target": {"$ref": "#/schemas/shared.Parent", "field": "id"},
                            "cardinality": "many-to-one",
                        },
                    }
                },
            },
            "shared.Query": {
                "group": {"$ref": "#/groups/shared"},
                "fields": {
                    "parentId": {
                        "kind": "property",
                        "$ref": "#/properties/primitives/shared.Id",
                        "optional": True,
                    }
                },
            },
        },
    }


def test_nullable_foreign_key_can_target_non_nullable_key() -> None:
    data = _base()
    result = validate_runtime_ir(DryvIR.model_validate(data))
    assert result.valid, result.diagnostics


def test_related_via_points_from_related_schema_back_to_owner() -> None:
    data = _base()
    data["schemas"]["shared.Parent"]["fields"]["children"] = {
        "kind": "schema",
        "$ref": "#/schemas/shared.Child",
        "array": {},
        "optional": True,
        "related": {
            "via": {
                "$ref": "#/schemas/shared.Child",
                "field": "parentId",
            },
            "cardinality": "one-to-many",
        },
    }
    result = validate_runtime_ir(DryvIR.model_validate(data))
    assert result.valid, result.diagnostics


def test_policy_can_compare_enum_context_to_scalar_literal() -> None:
    data = _base()
    data["expressions"] = {
        "shared.AdminRoleAllowed": {
            "group": {"$ref": "#/groups/shared"},
            "value": {
                "operator": "equal",
                "left": {"context": "role", "path": []},
                "right": {"value": "admin"},
            },
        }
    }
    data["policies"] = {
        "shared.AdminAccess": {
            "group": {"$ref": "#/groups/shared"},
            "context": {
                "requires": {
                    "role": {"$ref": "#/properties/enums/shared.Role"},
                }
            },
            "rule": {"$ref": "#/expressions/shared.AdminRoleAllowed"},
        }
    }
    result = validate_runtime_ir(DryvIR.model_validate(data))
    assert result.valid, result.diagnostics


def test_http_query_object_binds_one_structured_operation_input() -> None:
    data = _base()
    data["features"] = {"shared.Lookup": {"group": {"$ref": "#/groups/shared"}}}
    data["operations"] = {
        "shared.Find": {
            "group": {"$ref": "#/groups/shared"},
            "feature": {"$ref": "#/features/shared.Lookup"},
            "input": {"schema": {"$ref": "#/schemas/shared.Query"}},
            "facets": {
                "http": {
                    "method": "GET",
                    "path": "/items",
                    "inputs": [
                        {
                            "port": {
                                "$ref": "#/operations/shared.Find",
                                "direction": "input",
                            },
                            "source": {"kind": "query-object"},
                        }
                    ],
                }
            },
        }
    }
    result = validate_runtime_ir(DryvIR.model_validate(data))
    assert result.valid, result.diagnostics


def test_http_query_object_rejects_scalar_operation_input() -> None:
    data = _base()
    data["features"] = {"shared.Lookup": {"group": {"$ref": "#/groups/shared"}}}
    data["operations"] = {
        "shared.Find": {
            "group": {"$ref": "#/groups/shared"},
            "feature": {"$ref": "#/features/shared.Lookup"},
            "input": {
                "fields": [{"name": "id", "value": {"$ref": "#/properties/primitives/shared.Id"}}]
            },
            "facets": {
                "http": {
                    "method": "GET",
                    "path": "/items",
                    "inputs": [
                        {
                            "port": {
                                "$ref": "#/operations/shared.Find",
                                "direction": "input",
                                "field": "id",
                            },
                            "source": {"kind": "query-object"},
                        }
                    ],
                }
            },
        }
    }
    result = validate_runtime_ir(DryvIR.model_validate(data))
    assert any(item.code == "ir.http.query_object_type_invalid" for item in result.diagnostics)


def test_http_operations_must_belong_to_a_feature() -> None:
    data = _base()
    data["operations"] = {
        "shared.Ping": {
            "group": {"$ref": "#/groups/shared"},
            "facets": {"http": {"method": "GET", "path": "/ping"}},
        },
        "shared.Recalculate": {"group": {"$ref": "#/groups/shared"}},
    }
    result = validate_runtime_ir(DryvIR.model_validate(data))
    codes = [(item.code, item.path) for item in result.diagnostics]
    assert ("ir.http.feature_required", "operations.shared.Ping.feature") in codes
    # Operations without an HTTP facet stay valid as group-owned behaviour.
    assert not any(path.startswith("operations.shared.Recalculate") for _, path in codes)


def test_context_and_transition_fields_stay_out_of_create_and_edit_projections() -> None:
    data = _base()
    data["properties"] = {
        **data.get("properties", {}),
        "primitives": {
            **data.get("properties", {}).get("primitives", {}),
            "shared.Text": {"group": {"$ref": "#/groups/shared"}, "type": "string", "kind": "text"},
        },
    }
    text = {"kind": "property", "$ref": "#/properties/primitives/shared.Text"}
    data["schemas"] = {
        **data.get("schemas", {}),
        "shared.Challenge": {
            "group": {"$ref": "#/groups/shared"},
            "fields": {
                "owner": {**text, "mutation": "context"},
                "status": {**text, "mutation": "transition", "query": {"select": "default"}},
                "secret": {**text, "query": {"select": "never"}},
                "label": text,
            },
        },
        "shared.ChallengeCreate": {
            "group": {"$ref": "#/groups/shared"},
            "projection": {
                "source": {"$ref": "#/schemas/shared.Challenge"},
                "purpose": "create",
                "fields": {
                    "owner": {"from": "owner"},
                    "status": {"from": "status"},
                    "label": {"from": "label"},
                },
            },
        },
    }
    result = validate_runtime_ir(DryvIR.model_validate(data))
    invalid = {
        item.path
        for item in result.diagnostics
        if item.code == "ir.projection.purpose_field_invalid"
    }
    assert any(path.endswith("owner") for path in invalid)
    assert any(path.endswith("status") for path in invalid)
    assert not any(path.endswith("label") for path in invalid)


def _named_http(inputs: list[dict[str, Any]], path: str = "/items/{id}") -> dict[str, Any]:
    data = _base()
    data["features"] = {"shared.Lookup": {"group": {"$ref": "#/groups/shared"}}}
    data["operations"] = {
        "shared.Update": {
            "group": {"$ref": "#/groups/shared"},
            "feature": {"$ref": "#/features/shared.Lookup"},
            "input": {
                "fields": [
                    {"name": "id", "value": {"$ref": "#/properties/primitives/shared.Id"}},
                    {"name": "changes", "value": {"$ref": "#/schemas/shared.Query"}},
                ]
            },
            "facets": {"http": {"method": "PATCH", "path": path, "inputs": inputs}},
        }
    }
    return data


def _bind(field: str | None, source: dict[str, Any]) -> dict[str, Any]:
    port: dict[str, Any] = {"$ref": "#/operations/shared.Update", "direction": "input"}
    if field is not None:
        port["field"] = field
    return {"port": port, "source": source}


def _codes(data: dict[str, Any]) -> list[str]:
    return [item.code for item in validate_runtime_ir(DryvIR.model_validate(data)).diagnostics]


def test_http_binds_named_input_fields() -> None:
    data = _named_http(
        [
            _bind("id", {"kind": "path", "name": "id"}),
            _bind("changes", {"kind": "body"}),
        ]
    )
    assert _codes(data) == []


def test_http_requires_every_named_field_and_rejects_unknown_or_whole_inline_input() -> None:
    assert "ir.http.required_input_unbound" in _codes(
        _named_http([_bind("id", {"kind": "path", "name": "id"})])
    )
    assert "ir.facet.input_port_invalid" in _codes(
        _named_http([_bind("nope", {"kind": "path", "name": "id"})])
    )
    # The whole input can only be bound when the input is one schema.
    assert "ir.facet.input_port_invalid" in _codes(
        _named_http([_bind(None, {"kind": "body"})], "/items")
    )


def test_http_rejects_whole_query_object_that_also_binds_one_of_its_fields_to_the_path() -> None:
    """A path parameter that is also a field of the query-object schema is validated twice and demanded in the query."""
    data = _base()
    data["features"] = {"shared.Lookup": {"group": {"$ref": "#/groups/shared"}}}
    port = {"$ref": "#/operations/shared.Find", "direction": "input"}
    data["operations"] = {
        "shared.Find": {
            "group": {"$ref": "#/groups/shared"},
            "feature": {"$ref": "#/features/shared.Lookup"},
            "input": {"schema": {"$ref": "#/schemas/shared.Query"}},
            "facets": {
                "http": {
                    "method": "GET",
                    "path": "/items/{parentId}",
                    "inputs": [
                        {
                            "port": {**port, "field": "parentId"},
                            "source": {"kind": "path", "name": "parentId"},
                        },
                        {"port": port, "source": {"kind": "query-object"}},
                    ],
                }
            },
        }
    }
    assert "ir.facet.input_port_overlap" in _codes(data)
