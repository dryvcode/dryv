"""Facts the authoring styles need: text and null tests, retry growth, schedules, WebSocket
bindings, stream limits, relays and approval expiry. Each is checked on direct IR."""

from __future__ import annotations

from typing import Any

import pytest

from dryv.engine.contracts.semantic import DryvIR, ExpressionValue
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from dryv.engine.modules.semantic.validation.common.expressions import evaluate_expression

_G = {"$ref": "#/groups/g"}
_F = {"$ref": "#/features/g.F"}
_TEXT = "#/properties/primitives/Text"


def _port(op: str, field: str) -> dict[str, Any]:
    return {"$ref": f"#/operations/{op}", "direction": "input", "field": field}


def _op(fields: list[dict[str, Any]] | None = None, **extra: Any) -> dict[str, Any]:
    value: dict[str, Any] = {"group": _G, "feature": _F}
    if fields is not None:
        value["input"] = {"fields": fields}
    value.update(extra)
    return value


def _field(name: str, **extra: Any) -> dict[str, Any]:
    return {"name": name, "value": {"$ref": _TEXT}, **extra}


def _ir(operations: dict[str, Any], **extra: Any) -> DryvIR:
    return DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "facts",
            "info": {"title": "Facts", "version": "1"},
            "groups": {"g": {}},
            "features": {"g.F": {"group": _G}},
            "properties": {"primitives": {"Text": {"group": _G, "type": "string", "kind": "text"}}},
            "operations": operations,
            **extra,
        }
    )


def _codes(ir: DryvIR) -> list[str]:
    return sorted(
        item.code for item in validate_runtime_ir(ir).diagnostics if item.severity == "error"
    )


def _value(node: dict[str, Any]) -> ExpressionValue:
    return ExpressionValue.model_validate(node)


def _literal(value: object) -> dict[str, Any]:
    return {"value": value}


def _eval(node: dict[str, Any]) -> object:
    return evaluate_expression(_ir({}), _value(node))


# B01: text, null, empty and exists nodes, and the nullable truth table.


def test_text_matching_is_case_sensitive_and_unknown_for_null() -> None:
    text = _literal("Dryv Code")
    assert _eval({"function": "contains", "value": text, "operand": _literal("ryv")}) is True
    assert _eval({"function": "starts-with", "value": text, "operand": _literal("dryv")}) is False
    assert _eval({"function": "ends-with", "value": text, "operand": _literal("Code")}) is True
    assert _eval({"function": "contains", "value": _literal(None), "operand": text}) is None


def test_null_and_empty_nodes() -> None:
    assert _eval({"function": "is-null", "value": _literal(None)}) is True
    assert _eval({"function": "is-null", "value": _literal("x")}) is False
    assert _eval({"function": "is-empty", "value": _literal("")}) is True
    assert _eval({"function": "is-empty", "value": _literal(None)}) is None
    assert _eval({"function": "exists", "value": _literal(None)}) is False


def test_ordering_against_null_is_unknown_and_logic_is_three_valued() -> None:
    unknown = {"operator": "less-than", "left": _literal(None), "right": _literal(3)}
    yes, no = _literal(True), _literal(False)
    assert _eval(unknown) is None
    assert _eval({"operator": "not", "value": unknown}) is None
    assert _eval({"operator": "and", "values": [unknown, no]}) is False
    assert _eval({"operator": "and", "values": [unknown, yes]}) is None
    assert _eval({"operator": "or", "values": [unknown, yes]}) is True
    assert _eval({"operator": "or", "values": [unknown, no]}) is None


def test_text_match_on_a_number_is_refused() -> None:
    ir = _ir(
        {},
        expressions={
            "g.Bad": {
                "group": _G,
                "value": {"function": "contains", "value": _literal(3), "operand": _literal("x")},
            }
        },
    )
    assert _codes(ir) == ["ir.expression.operand_type_mismatch"]


# B12: retry growth.


def _retry(**retry: Any) -> list[str]:
    execution = {"retry": {"max_attempts": 4, **retry}}
    return _codes(_ir({"Read": _op(execution=execution, role="list")}))


def test_exponential_retry_is_accepted_for_a_read() -> None:
    assert _retry(backoff={"seconds": 1}, growth="exponential", ceiling={"seconds": 30}) == []


@pytest.mark.parametrize(
    ("retry", "code"),
    [
        ({"growth": "exponential"}, "ir.execution.retry_backoff_required"),
        (
            {"backoff": {"seconds": 10}, "ceiling": {"seconds": 5}},
            "ir.execution.retry_ceiling_invalid",
        ),
        ({"deadline": "call"}, "ir.execution.retry_deadline_invalid"),
    ],
)
def test_retry_shape_is_checked(retry: dict[str, Any], code: str) -> None:
    assert code in _retry(**retry)


# B11: schedules.


def _schedule(operation: dict[str, Any], **facet: Any) -> list[str]:
    facets = {"schedule": {"schedule": {"kind": "interval", "every": {"seconds": 60}}, **facet}}
    return _codes(_ir({"Purge": {**operation, "facets": facets}}))


def test_overlap_needs_replay_protection_and_local_rules_need_a_daily_schedule() -> None:
    codes = _schedule(_op(None), overlap="allow")
    assert codes == ["ir.schedule.overlap_unsafe"]


def test_a_daily_schedule_takes_local_time_rules() -> None:
    facets = {
        "schedule": {
            "schedule": {
                "kind": "daily",
                "hour": 3,
                "time_zone": "Africa/Nairobi",
                "skipped": "after",
                "repeated": "first",
            },
            "overlap": "skip",
            "missed": "merge",
        }
    }
    assert _codes(_ir({"Purge": _op(None, facets=facets)})) == []


# B14: WebSocket bindings.


def _socket(fields: list[dict[str, Any]], path: str, inputs: list[dict[str, Any]]) -> list[str]:
    facets = {"websocket": {"path": path, "inputs": inputs}}
    return _codes(_ir({"Interact": _op(fields, facets=facets)}))


def test_a_path_parameter_and_an_opening_message_place_every_required_input() -> None:
    inputs = [
        {
            "port": _port("Interact", "terminal_id"),
            "source": {"kind": "path", "name": "terminal_id"},
        },
        {"port": _port("Interact", "token"), "source": {"kind": "opening"}},
    ]
    fields = [_field("terminal_id"), _field("token")]
    assert _socket(fields, "/terminals/{terminal_id}", inputs) == []


def test_unbound_placeholders_and_inputs_are_reported() -> None:
    fields = [_field("terminal_id"), _field("token")]
    codes = _socket(fields, "/terminals/{terminal_id}", [])
    assert "ir.websocket.path_placeholder_unbound" in codes
    assert "ir.websocket.required_input_unbound" in codes


# B13: stream limits.


def _stream(limits: dict[str, Any], *, input_stream: bool = True) -> list[str]:
    fields = [_field("id"), _field("keys", **({"stream": True} if input_stream else {}))]
    return _codes(_ir({"Tail": _op(fields, execution={"stream": limits})}))


def test_stream_limits_are_accepted_on_a_streamed_input() -> None:
    limits = {
        "message_bytes": 4096,
        "buffer": 8,
        "pressure": "wait",
        "half_close": "allowed",
        "resume": {"kind": "cursor", "cursor": "id"},
    }
    assert _stream(limits) == []


@pytest.mark.parametrize(
    ("limits", "code"),
    [
        ({"half_close": "refused"}, "ir.stream.limits_without_stream"),
        ({"pressure": "fail"}, "ir.stream.pressure_unbounded"),
        ({"resume": {"kind": "cursor", "cursor": "keys"}}, "ir.stream.resume_cursor_invalid"),
    ],
)
def test_stream_limits_are_checked(limits: dict[str, Any], code: str) -> None:
    streamed = code != "ir.stream.limits_without_stream"
    assert code in _stream(limits, input_stream=streamed)


# B15: approval expiry and relays.


def _relay(**relay: Any) -> list[str]:
    run = _op([_field("command")], execution={"approval": [_port("Run", "command")]})
    run["execution"]["expiry"] = {"seconds": 300}
    ir = _ir(
        {"Run": run},
        policies={
            "g.Owner": {
                "group": _G,
                "role": "authorization",
                "context": {"provides": {"owner": {"$ref": _TEXT}}},
            }
        },
        applications={
            "worker": {"provides": [{"$ref": "#/operations/Run"}]},
            "api": {
                "relays": [
                    {
                        "application": {"$ref": "#/applications/worker"},
                        "operation": {"$ref": "#/operations/Run"},
                        "policies": [{"$ref": "#/policies/g.Owner"}],
                        **relay,
                    }
                ]
            },
        },
    )
    return _codes(ir)


def test_a_relay_to_an_approving_target_keeps_the_approval_exact() -> None:
    assert _relay() == []
    assert _relay(approvals="exact", expiry={"seconds": 60}) == []


def test_a_relay_cannot_outlast_the_target_approval() -> None:
    codes = _relay(approvals="exact", expiry={"seconds": 600})
    assert codes == ["ir.application.relay_expiry_invalid"]
