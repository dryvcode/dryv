"""A job retains the operation's result and belongs to a single trusted submitter."""

from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from dryv.engine.resources.canonical_ir import load_canonical_ir_scenario


def _document() -> dict[str, Any]:
    raw = yaml.safe_load(load_canonical_ir_scenario("complete").content)
    assert isinstance(raw, dict)
    return raw


def _codes(raw: dict[str, Any]) -> set[str]:
    result = validate_runtime_ir(DryvIR.model_validate(raw))
    return {item.code for item in result.diagnostics}


def test_scheduled_job_has_a_system_submitter_and_typed_result() -> None:
    raw = _document()
    assert not _codes(raw)
    operation = DryvIR.model_validate(raw).operations["PruneUsers"]
    job = operation.execution.job
    assert job is not None and job.inspect == job.cancel == "submitter"
    assert operation.output and operation.output.value.ref == "#/properties/primitives/Count"
    raw["operations"]["PruneUsers"].pop("facets")
    assert "ir.job.submitter_required" in _codes(raw)


@pytest.mark.parametrize("action", ["inspect", "cancel"])
def test_admin_cannot_be_an_implicit_job_owner(action: str) -> None:
    raw = _document()
    raw["operations"]["PruneUsers"]["execution"]["job"][action] = "admin"
    with pytest.raises(ValidationError, match=action):
        DryvIR.model_validate(raw)


def test_job_handle_cannot_be_public_cached_or_returned_as_a_completed_result() -> None:
    raw = _document()
    operation = raw["operations"]["ListUsers"]
    operation["execution"]["job"] = {}
    operation.pop("access")
    assert {
        "ir.job.mode_invalid",
        "ir.job.submitter_required",
        "ir.job.cache_invalid",
        "ir.job.status_invalid",
    } <= _codes(raw)
