from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.operations import operation_input_fields


def test_inline_inputs_report_the_values_a_caller_may_omit() -> None:
    ir = DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "test",
            "info": {"title": "Test", "version": "1"},
            "operations": {
                "Query": {
                    "group": {"$ref": "#/groups/things"},
                    "input": {
                        "fields": [
                            {"name": "root", "value": {"$ref": "#/properties/primitives/Text"}},
                            {
                                "name": "cursor",
                                "value": {"$ref": "#/properties/primitives/Text"},
                                "optional": True,
                            },
                        ]
                    },
                }
            },
        }
    )

    fields = operation_input_fields(ir, ir.operations["Query"])

    assert [(field.name, field.optional) for field in fields] == [("root", False), ("cursor", True)]


def test_schema_input_keeps_authored_order_with_inherited_fields_first() -> None:
    text = {"$ref": "#/properties/primitives/Text"}
    ir = DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "test",
            "info": {"title": "Test", "version": "1"},
            "groups": {"g": {}},
            "schemas": {
                "Base": {
                    "group": {"$ref": "#/groups/g"},
                    "fields": {"checkout": {"kind": "property", "ref": text["$ref"]}},
                },
                "WriteInput": {
                    "group": {"$ref": "#/groups/g"},
                    "extends": {"$ref": "#/schemas/Base"},
                    "field_order": ["path", "text", "expected_revision"],
                    "fields": {
                        "path": {"kind": "property", "ref": text["$ref"]},
                        "text": {"kind": "property", "ref": text["$ref"]},
                        "expected_revision": {"kind": "property", "ref": text["$ref"]},
                    },
                },
            },
            "operations": {
                "Write": {
                    "group": {"$ref": "#/groups/files"},
                    "input": {"schema": {"$ref": "#/schemas/WriteInput"}},
                }
            },
        }
    )

    names = [field.name for field in operation_input_fields(ir, ir.operations["Write"])]

    assert names == ["checkout", "path", "text", "expected_revision"]


def test_whole_json_input_reuse_requires_every_field_once() -> None:
    from dryv.engine.contracts.semantic.interfaces.facets import HttpFacet
    from dryv.engine.modules.semantic.operations import body_is_input

    ir = DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "test",
            "info": {"title": "Test", "version": "1"},
            "operations": {
                "Write": {
                    "group": {"$ref": "#/groups/files"},
                    "input": {
                        "fields": [
                            {"name": "id", "value": {"$ref": "#/properties/primitives/Text"}},
                            {
                                "name": "text",
                                "value": {"$ref": "#/properties/primitives/Text"},
                                "sensitive": True,
                            },
                        ]
                    },
                }
            },
        }
    )
    op = ir.operations["Write"]

    def binding(name: str, source: str = "body") -> HttpFacet:
        return HttpFacet.model_validate(
            {
                "method": "POST",
                "path": "/files",
                "inputs": [
                    {
                        "port": {"$ref": "#/operations/Write", "direction": "input", "field": name},
                        "source": {"kind": "body"}
                        if source == "body"
                        else {"kind": "query", "name": name},
                    },
                    {
                        "port": {
                            "$ref": "#/operations/Write",
                            "direction": "input",
                            "field": "text",
                        },
                        "source": {"kind": "body"},
                    },
                ],
            }
        )

    assert body_is_input(ir, op, binding("id"))
    assert not body_is_input(ir, op, binding("id", "query"))
    assert not body_is_input(ir, op, binding("text"))


def test_projection_reuse_needs_the_same_declared_source_contract() -> None:
    from dryv.engine.modules.semantic.schemas import reusable_projection

    ir = DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "test",
            "info": {"title": "Test", "version": "1"},
            "groups": {"users": {}},
            "schemas": {
                "Account": {
                    "group": {"$ref": "#/groups/users"},
                    "fields": {
                        "name": {
                            "kind": "property",
                            "$ref": "#/properties/primitives/Name",
                            "sensitive": True,
                        }
                    },
                },
                "AccountView": {
                    "group": {"$ref": "#/groups/users"},
                    "projection": {
                        "source": {"$ref": "#/schemas/Account"},
                        "purpose": "read",
                        "fields": {"name": {"from": "name"}},
                    },
                },
            },
        }
    )
    assert reusable_projection(ir, "AccountView")
    assert not reusable_projection(ir, "Account")
    view = ir.schemas["AccountView"]
    assert view.projection is not None
    field = view.projection.fields["name"]
    view.projection.fields["name"] = field.model_copy(update={"optional": True})
    assert not reusable_projection(ir, "AccountView")
