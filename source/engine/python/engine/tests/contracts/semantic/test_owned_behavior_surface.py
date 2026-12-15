from __future__ import annotations

import pytest
from pydantic import ValidationError

import dryv.engine.contracts.semantic as ir_contracts
from dryv.engine.contracts.semantic import (
    Application,
    DryvIR,
    Event,
    EventOperationListener,
    Feature,
    FeatureRef,
    Group,
    GroupRef,
    Operation,
    OperationInput,
    OperationOutput,
    OperationPortRef,
    OperationRef,
    SchemaRef,
    WorkflowPortRef,
    WorkflowStepRef,
)
from tests.support.ownership import TEST_GROUP


def test_root_has_no_detached_exposure_registry() -> None:
    assert "exposures" not in DryvIR.model_fields
    assert not hasattr(ir_contracts, "ExposureRef")
    assert not hasattr(ir_contracts, "EventExposure")
    assert not hasattr(ir_contracts, "OperationInputRef")
    assert not hasattr(ir_contracts, "OperationOutputRef")


def test_application_selects_groups_not_features() -> None:
    assert "groups" in Application.model_fields
    assert "features" not in Application.model_fields


def test_feature_requires_group_and_declarations_name_their_owner() -> None:
    feature = Feature(group=GroupRef(ref="#/groups/users"))
    assert feature.group.ref == "#/groups/users"

    with pytest.raises(ValidationError):
        Feature.model_validate({})
    with pytest.raises(ValidationError):
        Group.model_validate({"features": [{"$ref": "#/features/users.Accounts"}]})
    with pytest.raises(ValidationError):
        Feature.model_validate(
            {"group": {"$ref": "#/groups/users"}, "schemas": [{"$ref": "#/schemas/User"}]}
        )
    with pytest.raises(ValidationError):
        Operation.model_validate({})

    owned = Operation(
        group=GroupRef(ref="#/groups/users"),
        feature=FeatureRef(ref="#/features/users.Accounts"),
    )
    assert owned.feature is not None
    assert owned.feature.ref == "#/features/users.Accounts"


def test_operation_has_one_input_and_one_output() -> None:
    operation = Operation(
        group=TEST_GROUP,
        input=OperationInput(schema_=SchemaRef(ref="#/schemas/users.CreateUser")),
        output=OperationOutput(value=SchemaRef(ref="#/schemas/users.User")),
    )

    assert operation.input is not None and operation.input.schema_ is not None
    assert operation.input.schema_.ref == "#/schemas/users.CreateUser"
    assert operation.output is not None and operation.output.value.ref == "#/schemas/users.User"


@pytest.mark.parametrize(
    "value",
    [
        {},
        {"fields": []},
        {"fields": [{"value": {"$ref": "#/schemas/users.User"}}]},
        {
            "fields": [
                {"name": "user", "value": {"$ref": "#/schemas/users.User"}},
                {"name": "user", "value": {"$ref": "#/schemas/users.User"}},
            ]
        },
        {
            "schema": {"$ref": "#/schemas/users.User"},
            "fields": [{"name": "user", "value": {"$ref": "#/schemas/users.User"}}],
        },
    ],
)
def test_operation_input_fields_are_named_and_exclusive(value: object) -> None:
    with pytest.raises(ValidationError):
        OperationInput.model_validate(value)


def test_operation_port_refs_name_fields() -> None:
    with pytest.raises(ValidationError):
        OperationPortRef.model_validate(
            {"$ref": "#/operations/users.Create", "direction": "output", "field": "user"}
        )
    whole = OperationPortRef.model_validate(
        {"$ref": "#/operations/users.Create", "direction": "input"}
    )
    assert whole.field is None


def test_event_payload_and_listener_are_semantic_refs() -> None:
    event = Event(
        group=TEST_GROUP,
        payload=SchemaRef(ref="#/schemas/users.User"),
        delivery="at-least-once",
        listeners=[
            EventOperationListener(
                operation=OperationRef(ref="#/operations/notifications.SendWelcome")
            )
        ],
    )

    assert event.payload is not None and event.payload.ref == "#/schemas/users.User"
    assert event.listeners[0].kind == "operation"


def test_behavior_refs_reject_physical_port_and_step_paths() -> None:
    with pytest.raises(ValidationError):
        OperationPortRef.model_validate(
            {
                "$ref": "#/operations/users.Create/inputs/user",
                "direction": "input",
                "field": "user",
            }
        )
    with pytest.raises(ValidationError):
        WorkflowPortRef.model_validate(
            {
                "$ref": "#/workflows/users.CreateFlow/inputs/user",
                "direction": "input",
                "index": 0,
            }
        )
    with pytest.raises(ValidationError):
        WorkflowStepRef.model_validate(
            {
                "$ref": "#/workflows/users.CreateFlow/steps/create",
                "step": "create",
            }
        )
