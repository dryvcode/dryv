from __future__ import annotations

from copy import deepcopy
from typing import Any, Literal

import pytest

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation import validate_runtime_ir

RecordRole = Literal["detail", "list", "search", "update", "delete"]


def _base(role: RecordRole = "list") -> dict[str, Any]:
    operation: dict[str, Any] = {
        "group": {"$ref": "#/groups/orders"},
        "role": role,
        "access": {"policies": [{"$ref": "#/policies/orders.CurrentTenant"}]},
        "scope": {
            "bindings": [
                {
                    "target": {
                        "$ref": "#/schemas/orders.Order",
                        "field": "tenantId",
                    },
                    "source": {
                        "policy": {"$ref": "#/policies/orders.CurrentTenant"},
                        "name": "tenantId",
                    },
                }
            ]
        },
    }
    if role in {"list", "search"}:
        operation["input"] = {"schema": {"$ref": "#/schemas/orders.OrderQuery"}}
        operation["output"] = {"value": {"$ref": "#/schemas/orders.OrderRead"}}
    elif role == "update":
        operation["input"] = {
            "fields": [
                {"name": "id", "value": {"$ref": "#/properties/primitives/orders.Id"}},
                {"name": "body", "value": {"$ref": "#/schemas/orders.OrderEdit"}},
            ]
        }
        operation["output"] = {"value": {"$ref": "#/schemas/orders.OrderRead"}}
    elif role == "detail":
        operation["input"] = {
            "fields": [{"name": "id", "value": {"$ref": "#/properties/primitives/orders.Id"}}]
        }
        operation["output"] = {"value": {"$ref": "#/schemas/orders.OrderRead"}}
    else:
        operation["input"] = {
            "fields": [{"name": "id", "value": {"$ref": "#/properties/primitives/orders.Id"}}]
        }
    return {
        "version": "dryv.ir/v1alpha1",
        "key": "operation-scope",
        "info": {"title": "Operation scope", "version": "1"},
        "groups": {"orders": {}},
        "properties": {
            "primitives": {
                "orders.Id": {
                    "group": {"$ref": "#/groups/orders"},
                    "type": "string",
                    "kind": "format",
                    "format": "uuid",
                },
                "orders.Text": {
                    "group": {"$ref": "#/groups/orders"},
                    "type": "string",
                    "kind": "text",
                },
                "orders.Count": {
                    "group": {"$ref": "#/groups/orders"},
                    "type": "number",
                    "kind": "integer",
                },
            }
        },
        "schemas": {
            "orders.Order": {
                "group": {"$ref": "#/groups/orders"},
                "facets": {"storage": {"name": "Orders"}},
                "fields": {
                    "tenantId": {
                        "kind": "property",
                        "$ref": "#/properties/primitives/orders.Text",
                        "find": {"filter": ["equal"]},
                    },
                    "status": {
                        "kind": "property",
                        "$ref": "#/properties/primitives/orders.Text",
                        "find": {"filter": ["equal"]},
                    },
                },
            },
            "orders.OrderQuery": {
                "group": {"$ref": "#/groups/orders"},
                "projection": {
                    "source": {"$ref": "#/schemas/orders.Order"},
                    "purpose": "find",
                    "fields": {
                        "tenant": {"from": "tenantId"},
                        "status": {"from": "status"},
                    },
                },
            },
            "orders.OrderRead": {
                "group": {"$ref": "#/groups/orders"},
                "projection": {
                    "source": {"$ref": "#/schemas/orders.Order"},
                    "purpose": "read",
                    "fields": {
                        "tenantId": {"from": "tenantId"},
                        "status": {"from": "status"},
                    },
                },
            },
            "orders.OrderEdit": {
                "group": {"$ref": "#/groups/orders"},
                "projection": {
                    "source": {"$ref": "#/schemas/orders.Order"},
                    "purpose": "edit",
                    "fields": {"status": {"from": "status"}},
                },
            },
        },
        "policies": {
            "orders.CurrentTenant": {
                "group": {"$ref": "#/groups/orders"},
                "context": {
                    "provides": {"tenantId": {"$ref": "#/properties/primitives/orders.Text"}}
                },
            }
        },
        "operations": {"orders.FindOrders": operation},
    }


def _diagnostic_codes(data: dict[str, Any]) -> set[str]:
    return {item.code for item in validate_runtime_ir(DryvIR.model_validate(data)).diagnostics}


@pytest.mark.parametrize("role", ["detail", "list", "search", "update", "delete"])
def test_operation_scope_accepts_record_selecting_roles(role: RecordRole) -> None:
    result = validate_runtime_ir(DryvIR.model_validate(_base(role)))

    assert result.valid, result.diagnostics


def test_operation_scope_does_not_require_query_projection_for_detail_update_or_delete() -> None:
    for role in ("detail", "update", "delete"):
        result = validate_runtime_ir(DryvIR.model_validate(_base(role)))
        assert result.valid, result.diagnostics


def test_unscoped_operations_keep_existing_behavior() -> None:
    data = _base()
    del data["operations"]["orders.FindOrders"]["scope"]

    result = validate_runtime_ir(DryvIR.model_validate(data))

    assert result.valid, result.diagnostics


def test_a_handwritten_operation_may_scope_under_any_role() -> None:
    data = _base("delete")
    operation = data["operations"]["orders.FindOrders"]
    operation["role"] = "create"
    operation["input"] = {
        "fields": [{"name": "id", "value": {"$ref": "#/properties/primitives/orders.Id"}}]
    }
    operation.pop("output", None)

    assert "ir.operation.scope_role_invalid" not in _diagnostic_codes(data)


def test_operation_scope_requires_persistent_target_schema() -> None:
    data = _base()
    del data["schemas"]["orders.Order"]["facets"]

    assert "ir.operation.scope_target_not_persistent" in _diagnostic_codes(data)


def test_operation_scope_requires_resolved_target_field() -> None:
    data = _base()
    data["operations"]["orders.FindOrders"]["scope"]["bindings"][0]["target"]["field"] = "missing"

    assert "ir.operation.scope_target_field_unresolved" in _diagnostic_codes(data)


def test_operation_scope_policy_must_be_attached_to_operation() -> None:
    data = _base()
    data["operations"]["orders.FindOrders"]["access"]["policies"] = []

    assert "ir.operation.scope_policy_not_attached" in _diagnostic_codes(data)


def test_operation_scope_cannot_rely_on_a_member_of_an_either_group() -> None:
    data = _base()
    data["policies"]["orders.Support"] = {"group": {"$ref": "#/groups/orders"}, "custom": True}
    data["operations"]["orders.FindOrders"]["access"]["policies"] = [
        {
            "either": [
                {"$ref": "#/policies/orders.CurrentTenant"},
                {"$ref": "#/policies/orders.Support"},
            ]
        }
    ]

    assert "ir.operation.scope_policy_not_attached" in _diagnostic_codes(data)


def test_operation_scope_cannot_rely_on_an_included_policy() -> None:
    data = _base()
    data["policies"]["orders.Support"] = {
        "group": {"$ref": "#/groups/orders"},
        "custom": True,
        "includes": [{"$ref": "#/policies/orders.CurrentTenant"}],
    }

    assert "ir.operation.scope_policy_not_attached" in _diagnostic_codes(data)


def test_operation_scope_policy_must_provide_named_value() -> None:
    data = _base()
    data["operations"]["orders.FindOrders"]["scope"]["bindings"][0]["source"]["name"] = "missing"

    assert "ir.operation.scope_value_unprovided" in _diagnostic_codes(data)


def test_operation_scope_requires_value_type_to_match_target() -> None:
    data = _base()
    data["policies"]["orders.CurrentTenant"]["context"]["provides"]["tenantId"] = {
        "$ref": "#/properties/primitives/orders.Count"
    }

    assert "ir.operation.scope_value_type_mismatch" in _diagnostic_codes(data)


def test_operation_scope_rejects_duplicate_target_bindings() -> None:
    data = _base()
    bindings = data["operations"]["orders.FindOrders"]["scope"]["bindings"]
    bindings.append(deepcopy(bindings[0]))

    assert "ir.operation.scope_target_duplicate" in _diagnostic_codes(data)


def _owned() -> dict[str, Any]:
    data = _base()
    data["schemas"]["orders.Order"]["owner"] = [
        {
            "field": "tenantId",
            "policy": {"$ref": "#/policies/orders.CurrentTenant"},
            "name": "tenantId",
        }
    ]
    return data


def test_owned_records_accept_an_operation_scoped_by_the_declared_owner() -> None:
    assert not {code for code in _diagnostic_codes(_owned()) if "owner" in code}


def test_owned_records_reject_an_unscoped_operation() -> None:
    data = _owned()
    del data["operations"]["orders.FindOrders"]["scope"]

    assert "ir.operation.owner_scope_missing" in _diagnostic_codes(data)


def test_crossing_owners_requires_an_authorization_policy() -> None:
    data = _owned()
    operation = data["operations"]["orders.FindOrders"]
    del operation["scope"]
    operation["across"] = [{"$ref": "#/schemas/orders.Order"}]

    codes = _diagnostic_codes(data)

    assert "ir.operation.across_requires_authorization" in codes
    assert "ir.operation.owner_scope_missing" not in codes


def test_owner_must_be_filled_by_a_policy_value_of_its_type() -> None:
    data = _owned()
    data["schemas"]["orders.Order"]["owner"][0]["name"] = "missing"

    assert "ir.schema.owner_invalid" in _diagnostic_codes(data)


def _owned_through_a_relation() -> dict[str, Any]:
    data = _owned()
    order = data["schemas"]["orders.Order"]
    order["fields"]["id"] = {"kind": "property", "$ref": "#/properties/primitives/orders.Id"}
    data["schemas"]["orders.Line"] = {
        "group": {"$ref": "#/groups/orders"},
        "facets": {"storage": {"name": "Lines"}},
        "owner": [{"field": "orderId"}],
        "fields": {
            "orderId": {
                "kind": "property",
                "$ref": "#/properties/primitives/orders.Id",
                "relation": {
                    "cardinality": "many-to-one",
                    "target": {"$ref": "#/schemas/orders.Order", "field": "id"},
                },
            }
        },
    }
    return data


def test_a_record_owned_through_a_relation_is_not_reachable_unscoped() -> None:
    data = _owned_through_a_relation()
    data["schemas"]["orders.LineRead"] = {
        "group": {"$ref": "#/groups/orders"},
        "projection": {
            "source": {"$ref": "#/schemas/orders.Line"},
            "purpose": "read",
            "fields": {"orderId": {"from": "orderId"}},
        },
    }
    data["operations"]["orders.ListLines"] = {
        "group": {"$ref": "#/groups/orders"},
        "role": "list",
        "output": {"value": {"$ref": "#/schemas/orders.LineRead"}},
    }

    assert "ir.operation.owner_scope_missing" in _diagnostic_codes(data)


def test_a_record_owned_through_an_unowned_schema_is_rejected() -> None:
    data = _owned_through_a_relation()
    del data["schemas"]["orders.Order"]["owner"]

    assert "ir.schema.owner_invalid" in _diagnostic_codes(data)


def _two_owners() -> dict[str, Any]:
    data = _owned()
    order = data["schemas"]["orders.Order"]
    order["owner"].append({**order["owner"][0], "field": "accountId"})
    order["fields"]["accountId"] = {**order["fields"][order["owner"][0]["field"]]}
    for owner in order["owner"]:
        order["fields"][owner["field"]]["nullable"] = True
    return data


def test_alternative_owners_must_be_nullable() -> None:
    data = _two_owners()
    order = data["schemas"]["orders.Order"]
    del order["fields"]["accountId"]["nullable"]

    assert "ir.schema.owner_invalid" in _diagnostic_codes(data)


def test_one_alternative_binding_alone_is_rejected() -> None:
    data = _two_owners()
    order = data["schemas"]["orders.Order"]
    field = order["owner"][0]["field"]
    for operation in data["operations"].values():
        for binding in operation.get("scope", {}).get("bindings", []):
            if binding["target"]["field"] == field:
                binding["any_of"] = True

    assert "ir.operation.scope_alternative_invalid" in _diagnostic_codes(data)


def _order_event(data: dict[str, Any]) -> dict[str, Any]:
    operation = data.pop("operations")["orders.FindOrders"]
    live = {
        "path": "/orders/changed",
        "policies": operation["access"]["policies"],
        "scope": operation["scope"],
    }
    data["events"] = {
        "orders.Changed": {
            "group": {"$ref": "#/groups/orders"},
            "delivery": "at-most-once",
            "payload": {"$ref": "#/schemas/orders.Order"},
            "live": live,
        }
    }
    return live


def test_live_scope_accepts_either_nullable_owner_and_no_other_alternatives() -> None:
    data = _two_owners()
    bindings = _order_event(data)["scope"]["bindings"]
    bindings[0]["any_of"] = True
    other = deepcopy(bindings[0])
    other["target"]["field"] = "accountId"
    bindings.append(other)
    assert not _diagnostic_codes(data)
    unrelated = deepcopy(other)
    unrelated["target"]["field"] = "status"
    bindings.append(unrelated)
    assert "ir.event.live_unauthorized" in _diagnostic_codes(data)


def test_an_unrelated_binding_cannot_make_a_single_owner_optional() -> None:
    data = _owned()
    bindings = _order_event(data)["scope"]["bindings"]
    assert not _diagnostic_codes(data)
    bindings[0]["any_of"] = True
    alternative = deepcopy(bindings[0])
    alternative["target"]["field"] = "status"
    bindings.append(alternative)
    assert "ir.event.live_unauthorized" in _diagnostic_codes(data)


def test_live_across_requires_authorization_even_when_signed_in() -> None:
    data = _owned()
    live = _order_event(data)
    live.pop("scope")
    live["across"] = True
    assert "ir.event.live_unauthorized" in _diagnostic_codes(data)
    data["policies"]["orders.CurrentTenant"]["role"] = "authorization"
    assert not _diagnostic_codes(data)


@pytest.mark.parametrize("inline", [False, True])
def test_a_system_schedule_cannot_cross_owners_by_omitting_the_schema_scope(inline: bool) -> None:
    data = _owned()
    operation = data["operations"]["orders.FindOrders"]
    operation.pop("scope")
    if inline:
        operation.pop("output")
        operation["input"] = {
            "fields": [{"name": "order", "value": {"$ref": "#/schemas/orders.Order"}}]
        }
    operation["facets"] = {
        "schedule": {
            "schedule": {"kind": "daily", "hour": 3, "minute": 0, "time_zone": "Africa/Nairobi"}
        }
    }
    assert "ir.operation.owner_scope_missing" in _diagnostic_codes(data)
    operation["across"] = [{"$ref": "#/schemas/orders.Order"}]
    assert "ir.operation.across_requires_authorization" in _diagnostic_codes(data)
    data["policies"]["orders.CurrentTenant"]["role"] = "authorization"
    assert not _diagnostic_codes(data)
