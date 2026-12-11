from __future__ import annotations

from typing import Any

import yaml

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


def test_http_requires_every_operation_input_port_to_be_bound() -> None:
    data = _document()
    data["operations"]["CreateRequest"]["facets"]["http"]["inputs"].pop()

    assert "ir.http.required_input_unbound" in _codes(data)


def test_workflow_step_requires_every_target_input_port_to_be_bound() -> None:
    data = _document()
    data["workflows"]["RequestIntake"]["steps"]["create"]["inputs"].pop()

    assert "ir.workflow.target_input_unbound" in _codes(data)


def test_workflow_requires_every_declared_output_to_have_one_binding() -> None:
    data = _document()
    data["workflows"]["RequestIntake"]["output_bindings"] = []

    assert "ir.workflow.output_unbound" in _codes(data)


def test_field_source_requires_every_source_operation_input_to_be_bound() -> None:
    data = _document()
    data["operations"]["ListProviders"]["input"] = {
        "fields": [{"name": "providerId", "value": {"$ref": "#/properties/primitives/uuid"}}]
    }

    assert "ir.source.input_port_unbound" in _codes(data)


def test_field_source_output_remains_purpose_neutral() -> None:
    data = _document()

    result = validate_runtime_ir(DryvIR.model_validate(data))

    assert result.valid, result.diagnostics
