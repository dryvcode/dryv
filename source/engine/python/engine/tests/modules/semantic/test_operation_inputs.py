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
