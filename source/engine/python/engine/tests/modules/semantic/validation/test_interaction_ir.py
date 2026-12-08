from __future__ import annotations

import json
from copy import deepcopy
from typing import Any

import pytest
from pydantic import ValidationError

import dryv.engine.contracts.semantic as ir_contracts
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.serialization import serialize_ir_json
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def _base() -> dict[str, Any]:
    return {
        "version": "dryv.ir/v1alpha1",
        "key": "interaction",
        "info": {"title": "Interaction", "version": "1"},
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
                "fields": {
                    "id": {"kind": "property", "$ref": "#/properties/primitives/Id"},
                    "status": {"kind": "property", "$ref": "#/properties/primitives/Text"},
                    "customer": {"kind": "schema", "$ref": "#/schemas/Customer"},
                },
            },
            "OrderIdentity": {
                "group": {"$ref": "#/groups/default"},
                "fields": {"id": {"kind": "property", "$ref": "#/properties/primitives/Id"}},
            },
            "TenantIdentity": {
                "group": {"$ref": "#/groups/default"},
                "fields": {"id": {"kind": "property", "$ref": "#/properties/primitives/Id"}},
            },
            "UpdateOrderInput": {
                "group": {"$ref": "#/groups/default"},
                "fields": {
                    "order": {"kind": "schema", "$ref": "#/schemas/OrderIdentity"},
                    "tenant": {"kind": "schema", "$ref": "#/schemas/TenantIdentity"},
                    "name": {"kind": "property", "$ref": "#/properties/primitives/Text"},
                    "notes": {"kind": "property", "$ref": "#/properties/primitives/Text"},
                },
            },
        },
        "operations": {
            "GetOrder": {
                "group": {"$ref": "#/groups/default"},
                "output": {"value": {"$ref": "#/schemas/Order"}},
            },
            "UpdateOrder": {
                "group": {"$ref": "#/groups/default"},
                "input": {"schema": {"$ref": "#/schemas/UpdateOrderInput"}},
                "output": {"value": {"$ref": "#/schemas/Order"}},
            },
            "CancelOrder": {
                "group": {"$ref": "#/groups/default"},
                "input": {
                    "fields": [{"name": "id", "value": {"$ref": "#/properties/primitives/Id"}}]
                },
            },
            "Ping": {"group": {"$ref": "#/groups/default"}},
        },
        "surfaces": {"Web": {"kind": "web"}, "Mobile": {"kind": "mobile"}},
        "views": {
            "OrderDetail": {
                "group": {"$ref": "#/groups/default"},
                "context": {
                    "orderId": {"$ref": "#/properties/primitives/Id"},
                    "tenantId": {"$ref": "#/properties/primitives/Id"},
                    "cancelId": {"$ref": "#/properties/primitives/Id"},
                },
                "parts": {
                    "details": {
                        "kind": "present",
                        "source": {
                            "port": {
                                "$ref": "#/operations/GetOrder",
                                "direction": "output",
                            },
                            "select": [["id"], ["status"], ["customer", "address", "city"]],
                        },
                    },
                    "edit": {
                        "kind": "collect",
                        "target": {
                            "port": {
                                "$ref": "#/operations/UpdateOrder",
                                "direction": "input",
                            },
                            "collect": [["name"], ["notes"]],
                            "context": [
                                {
                                    "path": ["order", "id"],
                                    "source": {"$ref": "#/views/OrderDetail", "context": "orderId"},
                                },
                                {
                                    "path": ["tenant", "id"],
                                    "source": {
                                        "$ref": "#/views/OrderDetail",
                                        "context": "tenantId",
                                    },
                                },
                            ],
                        },
                    },
                    "cancel": {
                        "kind": "invoke",
                        "operation": {"$ref": "#/operations/CancelOrder"},
                        "context": [
                            {
                                "target": {
                                    "$ref": "#/operations/CancelOrder",
                                    "direction": "input",
                                    "field": "id",
                                },
                                "source": {"$ref": "#/views/OrderDetail", "context": "cancelId"},
                            }
                        ],
                    },
                    "ping": {"kind": "invoke", "operation": {"$ref": "#/operations/Ping"}},
                },
                "presentations": {
                    "web": {"surface": {"$ref": "#/surfaces/Web"}},
                    "mobile": {"surface": {"$ref": "#/surfaces/Mobile"}},
                },
            }
        },
        "groups": {"default": {"description": "Default owning group"}},
    }


def _validate(data: dict[str, Any]) -> Any:
    return validate_runtime_ir(DryvIR.model_validate(data))


def _codes(data: dict[str, Any]) -> set[str]:
    return {item.code for item in _validate(data).diagnostics}


def test_view_with_no_context_is_valid() -> None:
    data = _base()
    data["views"] = {
        "Empty": {
            "group": {"$ref": "#/groups/default"},
        }
    }
    assert _validate(data).valid


def test_view_accepts_property_and_schema_context_refs() -> None:
    data = _base()
    view = data["views"]["OrderDetail"]
    view["context"]["order"] = {"$ref": "#/schemas/Order"}
    assert _validate(data).valid


def test_present_part_can_use_whole_operation_output() -> None:
    data = _base()
    data["views"]["OrderDetail"]["parts"]["details"]["source"].pop("select")
    assert _validate(data).valid


def test_present_part_selects_multiple_and_nested_fields() -> None:
    assert _validate(_base()).valid


def test_present_part_rejects_invalid_output_selection() -> None:
    data = _base()
    data["views"]["OrderDetail"]["parts"]["details"]["source"]["select"].append(
        ["customer", "missing"]
    )
    assert "ir.part.present.path_unresolved" in _codes(data)


def test_collect_part_can_collect_whole_operation_input() -> None:
    data = _base()
    data["views"]["OrderDetail"]["parts"] = {
        "whole": {
            "kind": "collect",
            "target": {
                "port": {
                    "$ref": "#/operations/UpdateOrder",
                    "direction": "input",
                }
            },
        }
    }
    assert _validate(data).valid


def test_collect_part_supports_selected_fields_and_view_context_mapping() -> None:
    assert _validate(_base()).valid


def test_collect_context_key_can_differ_from_target_path() -> None:
    data = _base()
    binding = data["views"]["OrderDetail"]["parts"]["edit"]["target"]["context"][0]
    assert binding["path"] == ["order", "id"]
    assert binding["source"]["context"] == "orderId"
    assert _validate(data).valid


def test_collect_part_rejects_invalid_view_context_key() -> None:
    data = _base()
    data["views"]["OrderDetail"]["parts"]["edit"]["target"]["context"][0]["source"]["context"] = (
        "missing"
    )
    assert "ir.view.context_unresolved" in _codes(data)


def test_collect_part_rejects_invalid_operation_input_path() -> None:
    data = _base()
    data["views"]["OrderDetail"]["parts"]["edit"]["target"]["context"][0]["path"] = [
        "order",
        "missing",
    ]
    assert "ir.part.collect.context_path_unresolved" in _codes(data)


def test_collect_part_rejects_incompatible_context_type() -> None:
    data = _base()
    data["views"]["OrderDetail"]["context"]["orderId"] = {"$ref": "#/properties/primitives/Text"}
    assert "ir.part.collect.context_type_mismatch" in _codes(data)


def test_collect_part_rejects_conflicting_collect_and_context_paths() -> None:
    data = _base()
    data["views"]["OrderDetail"]["parts"]["edit"]["target"]["collect"].append(["order"])
    assert "ir.part.collect.path_conflict" in _codes(data)


def test_collect_part_rejects_unsatisfied_required_input_meaning() -> None:
    data = _base()
    data["views"]["OrderDetail"]["parts"]["edit"]["target"]["collect"] = [["name"]]
    assert "ir.part.collect.input_unsatisfied" in _codes(data)


def test_invoke_part_resolves_operation_and_context_inputs() -> None:
    assert _validate(_base()).valid


def test_invoke_part_rejects_missing_required_input_binding() -> None:
    data = _base()
    data["views"]["OrderDetail"]["parts"]["cancel"].pop("context")
    assert "ir.part.invoke.input_unbound" in _codes(data)


def _with_present_context(*, bind: list[str] | None = None) -> dict[str, Any]:
    """A view whose present part reads FindOrder, whose inputs are an id and a tenant, from context."""
    data = _base()
    data["operations"]["FindOrder"] = {
        "group": {"$ref": "#/groups/default"},
        "input": {
            "fields": [
                {"name": "id", "value": {"$ref": "#/properties/primitives/Id"}},
                {"name": "tenant", "value": {"$ref": "#/properties/primitives/Id"}},
            ]
        },
        "output": {"value": {"$ref": "#/schemas/Order"}},
    }
    contexts = {"id": "orderId", "tenant": "tenantId"}
    data["views"]["OrderDetail"]["parts"]["found"] = {
        "kind": "present",
        "source": {"port": {"$ref": "#/operations/FindOrder", "direction": "output"}},
        "context": [
            {
                "target": {"$ref": "#/operations/FindOrder", "direction": "input", "field": field},
                "source": {"$ref": "#/views/OrderDetail", "context": contexts[field]},
            }
            for field in (bind if bind is not None else ["id", "tenant"])
        ],
    }
    return data


def test_present_part_supplies_operation_inputs_from_view_context() -> None:
    assert _validate(_with_present_context()).valid


def test_present_part_rejects_missing_required_input_binding() -> None:
    assert "ir.part.present.input_unbound" in _codes(_with_present_context(bind=["id"]))


def test_present_part_rejects_unknown_input_field() -> None:
    data = _with_present_context()
    data["views"]["OrderDetail"]["parts"]["found"]["context"][0]["target"]["field"] = "missing"
    assert "ir.part.present.input_port_invalid" in _codes(data)


def test_present_part_rejects_input_bound_twice() -> None:
    data = _with_present_context()
    data["views"]["OrderDetail"]["parts"]["found"]["context"].append(
        data["views"]["OrderDetail"]["parts"]["found"]["context"][0]
    )
    with pytest.raises(ValidationError):
        DryvIR.model_validate(data)


def test_present_part_rejects_incompatible_context_type() -> None:
    data = _with_present_context()
    data["views"]["OrderDetail"]["context"]["label"] = {"$ref": "#/properties/primitives/Text"}
    data["views"]["OrderDetail"]["parts"]["found"]["context"][0]["source"]["context"] = "label"
    assert "ir.part.present.context_type_mismatch" in _codes(data)


def test_present_part_rejects_empty_or_output_context_bindings() -> None:
    data = _with_present_context()
    data["views"]["OrderDetail"]["parts"]["found"]["context"] = []
    with pytest.raises(ValidationError):
        DryvIR.model_validate(data)
    data = _with_present_context()
    data["views"]["OrderDetail"]["parts"]["found"]["context"][0]["target"]["direction"] = "output"
    with pytest.raises(ValidationError):
        DryvIR.model_validate(data)


def test_present_part_context_round_trips_through_serialization() -> None:
    ir = DryvIR.model_validate(_with_present_context())
    restored = DryvIR.model_validate(json.loads(serialize_ir_json(ir)))
    assert restored.views["OrderDetail"].parts["found"].context is not None  # type: ignore[union-attr]


def test_view_supports_multiple_flat_parts() -> None:
    ir = DryvIR.model_validate(_base())
    assert set(ir.views["OrderDetail"].parts) == {"details", "edit", "cancel", "ping"}


def test_view_presentation_points_to_surface() -> None:
    ir = DryvIR.model_validate(_base())
    assert ir.views["OrderDetail"].presentations["web"].surface.ref == "#/surfaces/Web"


def test_view_supports_multiple_presentations() -> None:
    ir = DryvIR.model_validate(_base())
    assert set(ir.views["OrderDetail"].presentations) == {"web", "mobile"}


def test_root_ir_has_no_presentations_registry() -> None:
    assert "presentations" not in DryvIR.model_fields


def test_public_ir_has_no_presentation_ref() -> None:
    assert not hasattr(ir_contracts, "PresentationRef")
    assert not hasattr(ir_contracts, "Presentation")


def test_old_part_shape_is_rejected() -> None:
    data = _base()
    data["views"]["OrderDetail"]["parts"]["legacy"] = {
        "presents": {},
        "collects": {},
        "invocation": None,
    }
    with pytest.raises(ValidationError):
        DryvIR.model_validate(data)


def test_old_root_presentation_shape_is_rejected() -> None:
    data = _base()
    data["presentations"] = {
        "Page": {
            "view": {"$ref": "#/views/OrderDetail"},
            "surface": {"$ref": "#/surfaces/Web"},
        }
    }
    with pytest.raises(ValidationError):
        DryvIR.model_validate(data)


def test_interaction_serialization_is_deterministic() -> None:
    first = DryvIR.model_validate(_base())
    data = deepcopy(_base())
    view = data["views"]["OrderDetail"]
    view["parts"] = dict(reversed(list(view["parts"].items())))
    second = DryvIR.model_validate(data)
    assert serialize_ir_json(first) == serialize_ir_json(second)


def test_interaction_json_round_trip_preserves_new_shape() -> None:
    original = DryvIR.model_validate(_base())
    serialized = serialize_ir_json(original)
    loaded = DryvIR.model_validate(json.loads(serialized))
    assert loaded == original
    dumped = loaded.model_dump(mode="json", by_alias=True, exclude_none=True)
    assert "presentations" not in dumped
    assert dumped["views"]["OrderDetail"]["parts"]["details"]["kind"] == "present"
