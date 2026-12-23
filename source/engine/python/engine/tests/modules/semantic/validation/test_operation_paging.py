"""Sizes on a custom list must have the same scalar meaning as on a query."""

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation.definitions.operation_paging import (
    validate_operation_paging,
)


def test_custom_size_must_be_a_distinct_optional_integer_for_a_default() -> None:
    group = {"$ref": "#/groups/base"}
    number = {"$ref": "#/properties/primitives/Count"}
    label = {"$ref": "#/properties/primitives/Label"}
    for size, optional, bind, valid in [
        (number, True, "limit", True),
        (label, True, "limit", False),
        (number, False, "limit", False),
        (number, True, "after", False),
    ]:
        ir = DryvIR.model_validate(
            {
                "version": "dryv.ir/v1alpha1",
                "key": "custom",
                "info": {"title": "Lists", "version": "1"},
                "groups": {"base": {}},
                "properties": {
                    "primitives": {
                        "Count": {"group": group, "type": "number", "kind": "integer"},
                        "Label": {"group": group, "type": "string", "kind": "text"},
                    }
                },
                "schemas": {
                    "Page": {
                        "group": group,
                        "fields": {
                            "items": {"kind": "property", **label, "array": {}},
                            "next": {"kind": "property", **label, "optional": True},
                        },
                    }
                },
                "operations": {
                    "Browse": {
                        "group": group,
                        "input": {
                            "fields": [
                                {
                                    "name": "limit",
                                    "value": size,
                                    "optional": True if optional else None,
                                },
                                {"name": "after", "value": label, "optional": True},
                            ]
                        },
                        "output": {"value": {"$ref": "#/schemas/Page"}},
                        "paging": {
                            "kind": "keyset",
                            "inputs": {"limit": bind, "after": "after"},
                            "outputs": {"items": "items", "next": "next"},
                            "max_limit": 10,
                            "default_limit": 5,
                        },
                    }
                },
            }
        )
        errors = validate_operation_paging(ir, ir.operations["Browse"], "/operations/Browse")
        assert (not errors) is valid
        assert all(error.code == "ir.operation.paging_invalid" for error in errors)
