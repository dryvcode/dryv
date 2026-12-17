from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.schemas import effective_field
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def document() -> DryvIR:
    # Canonical JSON parsing boundary: the Engine materializes nested result schema nodes.
    return DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "query-proof",
            "info": {"title": "Query proof", "version": "0.1.0"},
            "groups": {"domain": {}},
            "properties": {
                "primitives": {
                    "domain.Text": {
                        "group": {"$ref": "#/groups/domain"},
                        "type": "string",
                        "kind": "text",
                    }
                }
            },
            "schemas": {
                "domain.Owner": {
                    "group": {"$ref": "#/groups/domain"},
                    "role": "entity",
                    "fields": {
                        "id": {"kind": "property", "$ref": "#/properties/primitives/domain.Text"},
                        "title": {
                            "kind": "property",
                            "$ref": "#/properties/primitives/domain.Text",
                        },
                    },
                    "facets": {
                        "storage": {"kind": "persistent", "name": "owners", "primary_key": ["id"]}
                    },
                },
                "domain.Item": {
                    "group": {"$ref": "#/groups/domain"},
                    "role": "entity",
                    "fields": {
                        "id": {"kind": "property", "$ref": "#/properties/primitives/domain.Text"},
                        "ownerId": {
                            "kind": "property",
                            "$ref": "#/properties/primitives/domain.Text",
                            "nullable": True,
                            "relation": {
                                "enforcement": "foreign-key",
                                "target": {"$ref": "#/schemas/domain.Owner", "field": "id"},
                                "cardinality": "many-to-one",
                            },
                        },
                    },
                    "facets": {
                        "storage": {"kind": "persistent", "name": "items", "primary_key": ["id"]}
                    },
                },
                "domain.Result": {
                    "group": {"$ref": "#/groups/domain"},
                    "from_query": {"query": {"$ref": "#/queries/domain.Read"}},
                },
            },
            "queries": {
                "domain.Read": {
                    "cardinality": "many",
                    "most": 100,
                    "group": {"$ref": "#/groups/domain"},
                    "root": {"$ref": "#/schemas/domain.Item"},
                    "select": {
                        "owner": {
                            "kind": "related",
                            "path": [
                                {
                                    "field": {"$ref": "#/schemas/domain.Item", "field": "ownerId"},
                                    "direction": "forward",
                                }
                            ],
                            "select": {
                                "title": {
                                    "kind": "field",
                                    "column": {
                                        "field": {
                                            "$ref": "#/schemas/domain.Owner",
                                            "field": "title",
                                        }
                                    },
                                }
                            },
                        }
                    },
                }
            },
        }
    )


def test_nested_results_have_deterministic_names_and_nullable_to_one() -> None:
    ir = document()
    assert "domain.ResultOwner" in ir.schemas
    assert validate_runtime_ir(ir).valid
    owner = effective_field(ir, "domain.Result", "owner")
    assert owner is not None and owner.ref == "#/schemas/domain.ResultOwner" and owner.nullable
    assert ir.model_dump_json(by_alias=True) == DryvIR.model_validate_json(
        ir.model_dump_json(by_alias=True)
    ).model_dump_json(by_alias=True)


def test_removing_a_selected_field_fails_before_generation() -> None:
    ir = document()
    ir.schemas["domain.Owner"].fields.pop("title")
    assert any(item.code == "ir.query.invalid" for item in validate_runtime_ir(ir).diagnostics)


def test_zero_or_one_without_a_unique_selector_is_rejected() -> None:
    ir = document()
    ir.queries["domain.Read"] = ir.queries["domain.Read"].model_copy(
        update={"cardinality": "zero-or-one"}
    )
    assert any("unique key" in item.message for item in validate_runtime_ir(ir).diagnostics)
