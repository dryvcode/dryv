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


def test_internal_tags_require_object_members_and_reserve_the_tag() -> None:
    from dryv.engine.modules.semantic.validation import validate_runtime_ir

    group = {"$ref": "#/groups/base"}
    ref = {"kind": "reference", "$ref": "#/schemas/Entry"}

    def contract(tag: str, primitive: bool = False) -> DryvIR:
        return DryvIR.model_validate(
            {
                "version": "dryv.ir/v1alpha1",
                "key": "notices",
                "info": {"title": "Notices", "version": "1"},
                "groups": {"base": {}},
                "properties": {
                    "primitives": {"Title": {"group": group, "kind": "text", "type": "string"}},
                    "unions": {
                        "Notice": {
                            "group": group,
                            "discriminant": tag,
                            "representation": "internal",
                            "members": {
                                "added": ref,
                                "removed": {"kind": "primitive", "name": "string"}
                                if primitive
                                else ref,
                            },
                            "examples": [{"kind": "added", "title": "Review"}],
                        }
                    },
                },
                "schemas": {
                    "Entry": {
                        "group": group,
                        "fields": {
                            "title": {"kind": "property", "$ref": "#/properties/primitives/Title"}
                        },
                    }
                },
                "operations": {
                    "Watch": {
                        "group": group,
                        "output": {"value": {"$ref": "#/properties/unions/Notice"}},
                    }
                },
            }
        )

    ir = contract("kind")
    checked = validate_runtime_ir(ir)
    assert checked.valid, checked.diagnostics
    text = rpc_schema(ir, ir.operations["Watch"], output=True)
    assert text
    added, removed = json.loads(text)["anyOf"]
    assert added["required"] == ["kind", "title"]
    assert added["additionalProperties"] is False
    assert set(added["properties"]) == {"title", "kind"}
    assert removed["properties"]["kind"]["enum"] == ["removed"]
    for bad, code in [
        (contract("title"), "ir.union.tag_collision"),
        (contract("kind", True), "ir.union.object_required"),
    ]:
        assert code in {d.code for d in validate_runtime_ir(bad).diagnostics}
