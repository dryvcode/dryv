from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from tests.support.paths import FIXTURES_ROOT

_FIXTURE = FIXTURES_ROOT / "validator" / "canonical_ir.yaml"


def _document() -> dict[str, Any]:
    value = yaml.safe_load(_FIXTURE.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def _codes(data: dict[str, Any]) -> set[str]:
    result = validate_runtime_ir(DryvIR.model_validate(data))
    return {item.code for item in result.diagnostics}


def test_present_part_requires_output_port() -> None:
    data = _document()
    data["views"]["RequestCreate"]["parts"]["result"]["source"]["port"]["direction"] = "input"
    assert "ir.part.present.port_invalid" in _codes(data)


def test_present_part_rejects_unknown_selected_path() -> None:
    data = _document()
    data["views"]["RequestCreate"]["parts"]["result"]["source"]["select"].append(["missing"])
    assert "ir.part.present.path_unresolved" in _codes(data)


def test_collect_part_requires_input_port() -> None:
    data = _document()
    data["views"]["RequestCreate"]["parts"]["provider"]["target"]["port"]["direction"] = "output"
    data["views"]["RequestCreate"]["parts"]["provider"]["target"]["port"].pop("field", None)
    assert "ir.part.collect.port_invalid" in _codes(data)


def test_collect_context_must_reference_same_view() -> None:
    data = _document()
    data["views"]["RequestCreate"]["parts"]["provider"]["target"] = {
        "port": {
            "$ref": "#/operations/CreateRequest",
            "direction": "input",
            "field": "uuid",
        },
        "collect": [["id"]],
        "context": [
            {
                "path": ["providerId"],
                "source": {"$ref": "#/views/Other", "context": "providerId"},
            }
        ],
    }
    assert "ir.view.context_scope_mismatch" in _codes(data)


def test_collect_rejects_path_overlap_between_user_and_context() -> None:
    data = _document()
    data["operations"]["CreateRequest"]["input"] = {"schema": {"$ref": "#/schemas/ServiceRequest"}}
    data["operations"]["CreateRequest"].pop("facets", None)
    data["operations"]["CreateRequest"]["execution"].pop("idempotency", None)
    data["views"]["RequestCreate"]["parts"]["provider"]["target"] = {
        "port": {
            "$ref": "#/operations/CreateRequest",
            "direction": "input",
        },
        "collect": [["providerId"]],
        "context": [
            {
                "path": ["providerId"],
                "source": {"$ref": "#/views/RequestCreate", "context": "providerId"},
            }
        ],
    }
    assert "ir.part.collect.path_conflict" in _codes(data)


def test_collect_requires_all_required_paths_when_partial() -> None:
    data = _document()
    data["operations"]["CreateRequest"]["input"] = {"schema": {"$ref": "#/schemas/ServiceRequest"}}
    data["operations"]["CreateRequest"].pop("facets", None)
    data["operations"]["CreateRequest"]["execution"].pop("idempotency", None)
    data["views"]["RequestCreate"]["parts"]["provider"]["target"] = {
        "port": {
            "$ref": "#/operations/CreateRequest",
            "direction": "input",
        },
        "collect": [["providerId"]],
    }
    assert "ir.part.collect.input_unsatisfied" in _codes(data)


def test_invoke_requires_all_operation_inputs() -> None:
    data = _document()
    data["views"]["RequestCreate"]["parts"]["invokeCreate"] = {
        "kind": "invoke",
        "operation": {"$ref": "#/operations/CreateRequest"},
        "context": [
            {
                "target": {
                    "$ref": "#/operations/CreateRequest",
                    "direction": "input",
                    "field": "uuid",
                },
                "source": {"$ref": "#/views/RequestCreate", "context": "providerId"},
            }
        ],
    }
    assert "ir.part.invoke.input_unbound" in _codes(data)


def test_view_local_presentation_requires_existing_surface() -> None:
    data = _document()
    data["views"]["RequestCreate"]["presentations"]["web"]["surface"] = {
        "$ref": "#/surfaces/missing"
    }
    assert "ir.surface.unresolved_reference" in _codes(data)


def test_root_presentation_registry_is_rejected() -> None:
    data = _document()
    data["presentations"] = {
        "Legacy": {
            "view": {"$ref": "#/views/RequestCreate"},
            "surface": {"$ref": "#/surfaces/web"},
        }
    }
    with pytest.raises(ValidationError):
        DryvIR.model_validate(data)


def test_old_broad_part_shape_is_rejected() -> None:
    data = _document()
    data["views"]["RequestCreate"]["parts"]["legacy"] = {
        "presents": {},
        "collects": {},
        "contains": [],
    }
    with pytest.raises(ValidationError):
        DryvIR.model_validate(data)


def test_interaction_registry_order_does_not_change_canonical_dump() -> None:
    first = _document()
    second = deepcopy(first)
    second["views"]["RequestCreate"]["parts"] = dict(
        reversed(list(second["views"]["RequestCreate"]["parts"].items()))
    )

    left = DryvIR.model_validate(first).model_dump(mode="json", by_alias=True, exclude_none=True)
    right = DryvIR.model_validate(second).model_dump(mode="json", by_alias=True, exclude_none=True)
    assert left == right
