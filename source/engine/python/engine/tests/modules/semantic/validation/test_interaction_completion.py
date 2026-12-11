from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.loading import DocumentFormat, loads
from dryv.engine.modules.semantic.serialization import serialize_ir_jsonl
from dryv.engine.modules.semantic.validation import inspect_runtime_ir, validate_runtime_ir


def _document() -> dict[str, Any]:
    return {
        "version": "dryv.ir/v1alpha1",
        "key": "interaction-completion",
        "info": {"title": "Interaction Completion", "version": "1"},
        "properties": {
            "primitives": {
                "Id": {
                    "group": {"$ref": "#/groups/default"},
                    "type": "string",
                    "kind": "format",
                    "format": "uuid",
                },
                "Text": {"group": {"$ref": "#/groups/default"}, "type": "string", "kind": "text"},
            }
        },
        "schemas": {
            "Address": {
                "group": {"$ref": "#/groups/default"},
                "fields": {"city": {"kind": "property", "$ref": "#/properties/primitives/Text"}},
            },
            "Customer": {
                "group": {"$ref": "#/groups/default"},
                "fields": {"address": {"kind": "schema", "$ref": "#/schemas/Address"}},
            },
            "Order": {
                "group": {"$ref": "#/groups/default"},
                "fields": {"customer": {"kind": "schema", "$ref": "#/schemas/Customer"}},
            },
            "OrderIdentity": {
                "group": {"$ref": "#/groups/default"},
                "fields": {"id": {"kind": "property", "$ref": "#/properties/primitives/Id"}},
            },
            "UpdateInput": {
                "group": {"$ref": "#/groups/default"},
                "fields": {
                    "order": {"kind": "schema", "$ref": "#/schemas/OrderIdentity"},
                    "name": {"kind": "property", "$ref": "#/properties/primitives/Text"},
                },
            },
        },
        "operations": {
            "Get": {
                "group": {"$ref": "#/groups/default"},
                "output": {"value": {"$ref": "#/schemas/Order"}},
            },
            "Update": {
                "group": {"$ref": "#/groups/default"},
                "input": {"schema": {"$ref": "#/schemas/UpdateInput"}},
            },
        },
        "surfaces": {"Web": {"kind": "web"}},
        "views": {
            "Order": {
                "group": {"$ref": "#/groups/default"},
                "context": {"orderId": {"$ref": "#/properties/primitives/Id"}},
                "parts": {
                    "details": {
                        "kind": "present",
                        "source": {
                            "port": {"$ref": "#/operations/Get", "direction": "output"},
                            "select": [["customer", "address", "city"]],
                        },
                    },
                    "edit": {
                        "kind": "collect",
                        "target": {
                            "port": {
                                "$ref": "#/operations/Update",
                                "direction": "input",
                            },
                            "collect": [["name"]],
                            "context": [
                                {
                                    "path": ["order", "id"],
                                    "source": {"$ref": "#/views/Order", "context": "orderId"},
                                }
                            ],
                        },
                    },
                },
                "presentations": {"web": {"surface": {"$ref": "#/surfaces/Web"}}},
            }
        },
        "groups": {"default": {"description": "Default owning group"}},
    }


def test_interaction_inspection_traces_exact_semantic_paths() -> None:
    ir = DryvIR.model_validate(_document())
    assert validate_runtime_ir(ir).valid

    inspection = inspect_runtime_ir(ir)
    targets = {item.target for item in inspection.dependencies}

    assert '#/operations/Get::output::path["customer","address","city"]' in targets
    assert '#/operations/Update::input::path["name"]' in targets
    assert '#/operations/Update::input::path["order","id"]' in targets
    assert "#/views/Order::context[orderId]" in targets


def test_interaction_jsonl_round_trip_uses_real_loader() -> None:
    original = DryvIR.model_validate(_document())
    serialized = serialize_ir_jsonl(original)
    loaded = loads(serialized, format=DocumentFormat.JSONL)

    assert isinstance(loaded, DryvIR)
    assert loaded == original
    assert "presentations" not in DryvIR.model_fields
    assert loaded.views["Order"].presentations["web"].surface.ref == "#/surfaces/Web"


def test_present_selection_rejects_empty_path_segments() -> None:
    data = _document()
    data["views"]["Order"]["parts"]["details"]["source"]["select"] = [["customer", "", "city"]]

    with pytest.raises(ValidationError, match="non-empty segments"):
        DryvIR.model_validate(data)


def test_collect_rejects_duplicate_collected_paths() -> None:
    data = _document()
    data["views"]["Order"]["parts"]["edit"]["target"]["collect"] = [
        ["name"],
        ["name"],
    ]

    with pytest.raises(ValidationError, match="must be unique"):
        DryvIR.model_validate(data)


def test_collect_rejects_duplicate_context_target_paths() -> None:
    data = _document()
    bindings = data["views"]["Order"]["parts"]["edit"]["target"]["context"]
    bindings.append(
        {
            "path": ["order", "id"],
            "source": {"$ref": "#/views/Order", "context": "orderId"},
        }
    )

    with pytest.raises(ValidationError, match="context binding paths must be unique"):
        DryvIR.model_validate(data)
