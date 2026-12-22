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
