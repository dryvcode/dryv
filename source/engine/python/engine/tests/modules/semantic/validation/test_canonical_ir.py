from __future__ import annotations

import json
from copy import deepcopy
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from dryv.engine.contracts.semantic import CanonicalValue, DryvIR, SchemaField
from dryv.engine.modules.semantic.validation import inspect_runtime_ir, validate_runtime_ir
from dryv.engine.resources.canonical_ir import (
    canonical_ir_coverage_gaps,
    canonical_ir_scenario_names,
    load_canonical_ir_scenario,
)
from tests.support.paths import FIXTURES_ROOT

_FIXTURE = FIXTURES_ROOT / "validator" / "canonical_ir.yaml"


def _document() -> dict[str, Any]:
    value = yaml.safe_load(_FIXTURE.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def _ref(value: str) -> dict[str, str]:
    return {"$ref": value}


def _codes(data: dict[str, Any]) -> set[str]:
    result = validate_runtime_ir(DryvIR.model_validate(data))
    return {item.code for item in result.diagnostics}


def test_complete_canonical_graph_validates_and_inspects() -> None:
    ir = DryvIR.model_validate(_document())
    result = validate_runtime_ir(ir)
    assert result.valid, result.diagnostics

    inspection = inspect_runtime_ir(ir)
    assert any(
        item.field == "#/schemas/ProviderUpdate::name" and item.source == "#/schemas/Provider::name"
        for item in inspection.lineage
    )
    assert any(
        item.source == "#/schemas/ServiceRequest/facets/storage/primary_key"
        and item.target == "#/schemas/ServiceRequest::id"
        and item.reason == "storage"
        for item in inspection.dependencies
    )
    assert any(
        item.source.endswith("/sources/providerOptions/output")
        and item.target == "#/operations/ListProviders::output"
        for item in inspection.dependencies
    )
    assert any(
        item.source == "#/features/requests.Requests"
        and item.target == "#/groups/requests"
        and item.reason == "composition"
        for item in inspection.dependencies
    )
    assert any(
        item.source == "#/schemas/ServiceRequest"
        and item.target == "#/features/requests.Requests"
        and item.reason == "composition"
        for item in inspection.dependencies
    )
    assert any(
        item.source == "#/events/RequestCreated/listeners"
        and item.target == "#/operations/IndexCreatedRequest"
        and item.reason == "listener"
        for item in inspection.dependencies
    )
    assert any(
        item.source == "#/schemas/ServiceRequest/fields/createdAt"
        and item.target == "#/properties/temporal/CreatedAt"
        for item in inspection.dependencies
    )
    assert any(
        item.source == "#/views/RequestCreate/parts/result"
        and item.target == "#/operations/CreateRequest::output"
        and item.reason == "binding"
        for item in inspection.dependencies
    )
    assert any(
        item.source == "#/views/RequestCreate/presentations/web"
        and item.target == "#/surfaces/web"
        and item.reason == "composition"
        for item in inspection.dependencies
    )


def test_field_default_is_direct_value_and_missing_means_no_default() -> None:
    base = {
        "kind": "property",
        "$ref": "#/properties/primitives/name",
        "optional": True,
        "nullable": True,
    }
    missing = SchemaField.model_validate(base)
    explicit_null = SchemaField.model_validate({**base, "default": None})
    structured = SchemaField.model_validate({**base, "default": {"label": "value"}})

    assert missing.default is None
    assert isinstance(explicit_null.default, CanonicalValue)
    assert explicit_null.default.root is None
    assert isinstance(structured.default, CanonicalValue)
    assert isinstance(structured.default.root, dict)

    dumped_missing = missing.model_dump(mode="json", by_alias=True, exclude_none=True)
    dumped_null = explicit_null.model_dump(mode="json", by_alias=True, exclude_none=True)
    assert "default" not in dumped_missing
    assert "default" in dumped_null and dumped_null["default"] is None


def test_schema_field_requires_kind_and_matching_reference() -> None:
    with pytest.raises(ValidationError):
        SchemaField.model_validate({"kind": "property"})
    with pytest.raises(ValidationError, match="property fields"):
        SchemaField.model_validate({"kind": "property", "$ref": "#/schemas/Provider"})
    with pytest.raises(ValidationError, match="schema fields"):
        SchemaField.model_validate({"kind": "schema", "$ref": "#/properties/primitives/name"})


def test_extends_keeps_inherited_fields_implicit() -> None:
    data = _document()
    data["schemas"]["BaseProvider"] = {
        "group": _ref("#/groups/platform"),
        "abstract": True,
        "fields": {"id": {"kind": "property", "$ref": "#/properties/primitives/uuid"}},
    }
    data["schemas"]["Provider"]["extends"] = _ref("#/schemas/BaseProvider")
    del data["schemas"]["Provider"]["fields"]["id"]

    ir = DryvIR.model_validate(data)
    result = validate_runtime_ir(ir)
    assert result.valid, result.diagnostics
    assert "id" not in ir.schemas["Provider"].fields


def test_inherited_field_cannot_be_redefined() -> None:
    data = _document()
    data["schemas"]["BaseProvider"] = {
        "group": _ref("#/groups/platform"),
        "abstract": True,
        "fields": {"id": {"kind": "property", "$ref": "#/properties/primitives/uuid"}},
    }
    data["schemas"]["Provider"]["extends"] = _ref("#/schemas/BaseProvider")
    assert "ir.schema.inherited_field_redefinition" in _codes(data)


def test_present_part_rejects_nonexistent_output_path() -> None:
    data = _document()
    data["views"]["RequestCreate"]["parts"]["result"]["source"]["select"].append(["missing"])
    assert "ir.part.present.path_unresolved" in _codes(data)


def test_present_part_requires_operation_output_port() -> None:
    data = _document()
    data["views"]["RequestCreate"]["parts"]["result"]["source"]["port"]["direction"] = "input"
    assert "ir.part.present.port_invalid" in _codes(data)


def test_collect_part_requires_operation_input_port() -> None:
    data = _document()
    data["views"]["RequestCreate"]["parts"]["provider"]["target"]["port"]["direction"] = "output"
    data["views"]["RequestCreate"]["parts"]["provider"]["target"]["port"].pop("field", None)
    assert "ir.part.collect.port_invalid" in _codes(data)


def test_invoke_requires_explicit_context_for_every_operation_input() -> None:
    data = _document()
    data["views"]["RequestCreate"]["parts"]["reindex"].pop("context")
    assert "ir.part.invoke.input_unbound" in _codes(data)


def test_invoke_context_must_reference_same_view() -> None:
    data = _document()
    data["views"]["RequestCreate"]["parts"]["reindex"]["context"][0]["source"]["$ref"] = (
        "#/views/OtherView"
    )
    assert "ir.view.context_scope_mismatch" in _codes(data)


def test_view_presentation_requires_existing_surface() -> None:
    data = _document()
    data["views"]["RequestCreate"]["presentations"]["web"]["surface"] = {
        "$ref": "#/surfaces/missing"
    }
    assert "ir.surface.unresolved_reference" in _codes(data)


def test_old_part_shape_is_rejected() -> None:
    data = _document()
    data["views"]["RequestCreate"]["parts"]["legacy"] = {
        "presents": {},
        "collects": {},
    }
    with pytest.raises(ValidationError):
        DryvIR.model_validate(data)


def test_root_presentations_registry_is_rejected() -> None:
    data = _document()
    data["presentations"] = {"legacy": {"surface": {"$ref": "#/surfaces/web"}}}
    with pytest.raises(ValidationError):
        DryvIR.model_validate(data)


def test_retry_rejects_effects_even_with_a_read_role() -> None:
    data = _document()
    create = data["operations"]["CreateRequest"]
    del create["execution"]["idempotency"]
    assert "ir.execution.retry_unsafe" in _codes(data)
    create["role"] = "detail"
    assert "ir.execution.retry_unsafe" in _codes(data)
    create["execution"]["retry"]["max_attempts"] = 1
    assert "ir.execution.retry_unsafe" not in _codes(data)


def test_retry_window_and_read_only_operations() -> None:
    data = _document()
    create = data["operations"]["CreateRequest"]["execution"]
    create["idempotency"]["retention"]["seconds"] = 1
    assert "ir.execution.retry_exceeds_retention" in _codes(data)
    create["idempotency"]["retention"]["seconds"] = 2
    read = data["operations"]["ListProviders"]
    read.setdefault("execution", {})["retry"] = {"max_attempts": 3}
    assert not _codes(data)
    read["effects"] = {"external": True}
    assert "ir.execution.retry_unsafe" in _codes(data)


def test_invalid_idempotency_key_is_rejected() -> None:
    data = _document()
    data["operations"]["CreateRequest"]["execution"]["idempotency"]["key"] = {
        "$ref": "#/operations/ListProviders",
        "direction": "input",
        "field": "uuid",
    }
    assert "ir.execution.idempotency_key_invalid" in _codes(data)


def test_http_unbound_placeholder_is_rejected() -> None:
    data = _document()
    data["operations"]["CreateRequest"]["facets"]["http"]["path"] = (
        "/providers/{providerId}/requests"
    )
    assert "ir.http.path_placeholder_unbound" in _codes(data)


def test_http_binding_must_target_owning_operation_port() -> None:
    data = _document()
    data["operations"]["CreateRequest"]["facets"]["http"]["inputs"][0]["port"] = {
        "$ref": "#/operations/ListProviders",
        "direction": "input",
        "field": "uuid",
    }
    assert "ir.facet.input_port_invalid" in _codes(data)


def test_event_listener_payload_must_match_listener_input() -> None:
    data = _document()
    data["operations"]["IndexCreatedRequest"]["input"]["schema"] = _ref("#/schemas/Provider")
    assert "ir.event.listener_input_incompatible" in _codes(data)


def test_workflow_value_flow_rejects_mismatched_source() -> None:
    data = _document()
    data["workflows"]["RequestIntake"]["steps"]["create"]["inputs"][0]["source"]["port"] = {
        "$ref": "#/workflows/RequestIntake",
        "direction": "input",
        "index": 1,
    }
    assert "ir.workflow.input_type_mismatch" in _codes(data)


def test_declaration_group_must_match_its_feature_group() -> None:
    data = _document()
    data["features"]["requests.Requests"]["group"] = _ref("#/groups/platform")
    assert "ir.feature.group_mismatch" in _codes(data)


def test_declaration_feature_must_exist() -> None:
    data = _document()
    data["schemas"]["ServiceRequest"]["feature"] = _ref("#/features/requests.Missing")
    assert "ir.feature.unresolved_reference" in _codes(data)


def test_declaration_without_feature_is_group_owned() -> None:
    data = _document()
    del data["schemas"]["ServiceRequest"]["feature"]
    assert validate_runtime_ir(DryvIR.model_validate(data)).valid


def test_schema_storage_unknown_effective_field_is_rejected() -> None:
    data = _document()
    data["schemas"]["ServiceRequest"]["facets"]["storage"]["primary_key"] = ["missing"]
    assert "ir.storage.field_unresolved" in _codes(data)


def test_abstract_schema_cannot_have_concrete_storage_name() -> None:
    data = _document()
    data["schemas"]["ServiceRequest"]["abstract"] = True
    assert "ir.storage.abstract_name_forbidden" in _codes(data)


def test_concrete_storage_requires_local_name() -> None:
    data = _document()
    del data["schemas"]["ServiceRequest"]["facets"]["storage"]["name"]
    assert "ir.storage.concrete_name_required" in _codes(data)


def test_inherited_primary_key_remains_implicit() -> None:
    data = _document()
    data["schemas"]["BaseRequest"] = {
        "group": _ref("#/groups/platform"),
        "abstract": True,
        "fields": {"baseId": {"kind": "property", "$ref": "#/properties/primitives/uuid"}},
        "facets": {"storage": {"primary_key": ["baseId"]}},
    }
    data["schemas"]["ServiceRequest"]["extends"] = _ref("#/schemas/BaseRequest")
    del data["schemas"]["ServiceRequest"]["facets"]["storage"]["primary_key"]

    ir = DryvIR.model_validate(data)
    result = validate_runtime_ir(ir)
    assert result.valid, result.diagnostics
    storage = ir.schemas["ServiceRequest"].facets
    assert storage is not None and storage.storage is not None
    assert storage.storage.name == "service_requests"
    assert storage.storage.primary_key is None


def test_inherited_primary_key_cannot_be_redefined() -> None:
    data = _document()
    data["schemas"]["BaseRequest"] = {
        "group": _ref("#/groups/platform"),
        "abstract": True,
        "fields": {"baseId": {"kind": "property", "$ref": "#/properties/primitives/uuid"}},
        "facets": {"storage": {"primary_key": ["baseId"]}},
    }
    data["schemas"]["ServiceRequest"]["extends"] = _ref("#/schemas/BaseRequest")
    assert "ir.storage.inherited_primary_key_redefinition" in _codes(data)


def test_concrete_stored_schema_is_inheritance_terminal() -> None:
    data = _document()
    data["schemas"]["ConcreteBase"] = {
        "group": _ref("#/groups/platform"),
        "fields": {"baseId": {"kind": "property", "$ref": "#/properties/primitives/uuid"}},
        "facets": {"storage": {"name": "concrete_base", "primary_key": ["baseId"]}},
    }
    data["schemas"]["ServiceRequest"]["extends"] = _ref("#/schemas/ConcreteBase")
    assert "ir.storage.concrete_parent_terminal" in _codes(data)


def test_deep_abstract_storage_rules_accumulate() -> None:
    data = _document()
    data["schemas"]["AbstractBase"] = {
        "group": _ref("#/groups/platform"),
        "abstract": True,
        "fields": {"baseId": {"kind": "property", "$ref": "#/properties/primitives/uuid"}},
        "facets": {"storage": {"primary_key": ["baseId"]}},
    }
    data["schemas"]["AbstractMiddle"] = {
        "group": _ref("#/groups/platform"),
        "abstract": True,
        "extends": _ref("#/schemas/AbstractBase"),
        "fields": {},
        "facets": {"storage": {"indexes": [{"fields": ["baseId"], "name": "base_lookup"}]}},
    }
    data["schemas"]["ServiceRequest"]["extends"] = _ref("#/schemas/AbstractMiddle")
    del data["schemas"]["ServiceRequest"]["facets"]["storage"]["primary_key"]

    result = validate_runtime_ir(DryvIR.model_validate(data))
    assert result.valid, result.diagnostics


def test_registry_insertion_order_does_not_change_canonical_dump() -> None:
    first = _document()
    second = deepcopy(first)
    second["operations"] = dict(reversed(list(second["operations"].items())))

    left = DryvIR.model_validate(first).model_dump(mode="json", by_alias=True, exclude_none=True)
    right = DryvIR.model_validate(second).model_dump(mode="json", by_alias=True, exclude_none=True)

    assert json.dumps(left, sort_keys=True, separators=(",", ":")) == json.dumps(
        right, sort_keys=True, separators=(",", ":")
    )


def test_engine_owned_canonical_complete_ir_covers_selection_vocabulary() -> None:
    assert canonical_ir_scenario_names() == ("complete",)

    scenario = load_canonical_ir_scenario("complete")

    assert scenario.ir.version == "dryv.ir/v1alpha1"
    assert scenario.ir.key == "canonical-complete"
    assert canonical_ir_coverage_gaps(scenario.ir) == ()


def test_unknown_engine_owned_canonical_ir_scenario_fails_explicitly() -> None:
    with pytest.raises(ValueError, match="unknown canonical IR scenario"):
        load_canonical_ir_scenario("missing")


@pytest.mark.parametrize("missing", ["retention", "boundary", "key"])
def test_replay_never_infers_identity_or_retention(missing: str) -> None:
    data = _document()
    del data["operations"]["CreateRequest"]["execution"]["idempotency"][missing]
    with pytest.raises(ValidationError, match=missing):
        DryvIR.model_validate(data)


def test_replay_requires_a_present_scalar_and_a_trusted_identity() -> None:
    data = _document()
    create = data["operations"]["CreateRequest"]
    key = create["input"]["fields"][1]
    key["optional"] = True
    assert "ir.execution.idempotency_key_invalid" in _codes(data)
    del key["optional"]
    key["value"] = _ref("#/schemas/ServiceRequest")
    assert "ir.execution.idempotency_key_invalid" in _codes(data)
    replay = create["execution"]["idempotency"]
    replay["key"] = "client"
    replay["boundary"] = {"policy": _ref("#/policies/Unknown"), "name": "tenant"}
    assert "ir.execution.idempotency_boundary_invalid" in _codes(data)
    replay["retention"]["seconds"] = 0
    with pytest.raises(ValidationError, match="seconds"):
        DryvIR.model_validate(data)


def test_client_key_is_metadata_and_does_not_add_an_input_field() -> None:
    data = _document()
    create = data["operations"]["CreateRequest"]
    create["execution"]["idempotency"]["key"] = "client"
    assert not _codes(data)
    inspect_runtime_ir(DryvIR.model_validate(data))


@pytest.mark.parametrize(
    "change",
    [
        {"$ref": "#/operations/ListUsers"},
        {"direction": "output"},
        {"field": "notAnInput"},
        {"path": ["doesNotExist"]},
    ],
)
def test_approval_has_to_name_its_own_input(change: dict[str, str]) -> None:
    data = yaml.safe_load(load_canonical_ir_scenario("complete").content)
    approval = data["operations"]["CreateUser"]["execution"]["approval"]
    approval[0].update(change)
    if change.get("direction") == "output":
        approval[0].pop("field")
    assert "ir.execution.approval_input_invalid" in _codes(data)


def test_approval_cannot_repeat_a_field_by_an_equivalent_schema_path() -> None:
    data = yaml.safe_load(load_canonical_ir_scenario("complete").content)
    approval = data["operations"]["CreateUser"]["execution"]["approval"]
    approval.append(
        {"$ref": "#/operations/CreateUser", "direction": "input", "path": ["externalCustomerId"]}
    )
    assert "ir.execution.approval_input_duplicate" in _codes(data)
