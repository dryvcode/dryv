"""A recursive value graph stays finite, closed and scoped to its public root."""

import json

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.execution.rpc_schemas import rpc_schema


def test_nested_union_input_describes_only_reachable_shapes() -> None:
    group = {"$ref": "#/groups/base"}
    ir = DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "tree",
            "info": {"title": "Tree", "version": "1"},
            "groups": {"base": {}},
            "properties": {
                "unions": {
                    "Choice": {
                        "group": group,
                        "discriminant": "kind",
                        "members": {
                            "node": {"kind": "reference", "$ref": "#/schemas/Node"},
                            "label": {"kind": "primitive", "name": "string"},
                        },
                    }
                }
            },
            "schemas": {
                "Node": {
                    "group": group,
                    "fields": {
                        "children": {
                            "kind": "property",
                            "$ref": "#/properties/unions/Choice",
                            "array": {"min": 0, "max": 3},
                            "nullable": True,
                            "optional": True,
                        }
                    },
                },
                "Hidden": {"group": group},
            },
            "operations": {
                "Inspect": {"group": group, "input": {"schema": {"$ref": "#/schemas/Node"}}}
            },
        }
    )
    text = rpc_schema(ir, ir.operations["Inspect"], output=False)
    assert text and "Hidden" not in text
    doc = json.loads(text)
    assert doc["required"] == []
    items, empty = doc["properties"]["children"]["anyOf"]
    assert empty == {"type": "null"}
    assert items["minItems"] == 0 and items["maxItems"] == 3
    union = doc["$defs"][items["items"]["$ref"].split("/")[-1]]
    node, label = union["anyOf"]
    assert node["properties"]["kind"]["enum"] == ["node"]
    assert node["properties"]["value"] == {"$ref": "#/$defs/schemas.Node"}
    assert label["properties"]["value"]["type"] == "string"
    assert doc["$defs"]["schemas.Node"]["properties"] == doc["properties"]
