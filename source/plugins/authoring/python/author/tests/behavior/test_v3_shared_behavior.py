"""v3 behavior authoring: expressions, policies, settings, events, workflows and diagnostics."""

import pytest

from dryv.author import dryv
from dryv.author.contracts import (
    ComparisonExpressionState,
    LogicalExpressionState,
    OperationState,
    ProbeExpressionState,
    UnaryExpressionState,
)
from dryv.author.modules.behavior.behavior import daily_at
from dryv.author.modules.behavior.events import listener_input, require_secret_free
from dryv.author.modules.behavior.expressions import expression as expr
from dryv.author.modules.behavior.policies import policy_all_of, policy_any_of
from dryv.author.modules.behavior.settings import Cache, Limit, Once, Retry, Timeout
from dryv.author.modules.snapshot.checks import explain_operation


def test_between_among_and_null_lower_to_existing_expression_nodes() -> None:
    between = expr.between(expr.value(5), expr.value(1), expr.value(9)).node()
    assert isinstance(between, LogicalExpressionState) and between.operator == "and"
    assert [
        item.operator for item in between.values if isinstance(item, ComparisonExpressionState)
    ] == [
        "greater-than-or-equal",
        "less-than-or-equal",
    ]
    one = expr.among(expr.value("a"), expr.value("a")).node()
    assert isinstance(one, ComparisonExpressionState) and one.operator == "equal"
    many = expr.among(expr.value("a"), expr.value("b"), expr.value("c")).node()
    assert isinstance(many, LogicalExpressionState) and many.operator == "or"
    assert len(many.values) == 2
    null = expr.is_null(expr.value(1)).node()
    assert isinstance(null, ProbeExpressionState) and null.function == "is-null"
    with pytest.raises(dryv.AuthoringError, match="at least one option"):
        expr.among(expr.value(1))


def test_iff_is_both_true_or_both_false() -> None:
    node = expr.iff(expr.value(True), expr.value(False)).node()
    assert isinstance(node, LogicalExpressionState) and node.operator == "or"
    both, neither = node.values
    assert isinstance(both, LogicalExpressionState) and both.operator == "and"
    assert isinstance(neither, LogicalExpressionState)
    assert all(isinstance(item, UnaryExpressionState) for item in neither.values)


def test_operators_build_contracts_and_truth_tests_are_refused() -> None:
    left = expr.value(1)
    combined = (left < 5) & ~(left >= 3) | left.is_null()
    assert isinstance(combined.node(), LogicalExpressionState)
    assert (left + 1).node() is not None
    with pytest.raises(TypeError, match="not a truth value"):
        bool(left < 5)
    with pytest.raises(TypeError):
        _ = left < 5 and left > 1


def test_policy_composition_flattens_required_sets_and_keeps_alternatives() -> None:
    group = dryv.Group("access")
    verified = group.policy("Verified", custom=True)
    member = group.policy("Member", custom=True)
    author = group.policy("Author", custom=True)
    editor = group.policy("Editor", custom=True)
    access = policy_all_of(verified, member)
    can_edit = policy_all_of(access, policy_any_of(author, editor), verified)
    assert len(can_edit) == 3
    assert policy_any_of(author) is author
    with pytest.raises(dryv.AuthoringError, match="includes them"):
        policy_any_of(access, editor)
    with pytest.raises(dryv.AuthoringError, match="at least one"):
        policy_all_of()


def test_shared_execution_settings_apply_to_each_operation_without_being_consumed() -> None:
    group = dryv.Group("settings")
    text = group.property("Text", dryv.Property.string())

    class Request(dryv.Input):
        key = dryv.Field(text)

    standard = Retry(attempts=3, backoff=2)
    first = group.operation("First", dryv.Operation(input=Request, output=text))
    second = group.operation("Second", dryv.Operation(input=Request, output=text))
    for operation in (first, second):
        operation.raw.use(standard, Timeout(30), Cache(60))
    states = {
        item.name: item.state
        for item in dryv.App("settings").groups(group).snapshot().declarations
        if isinstance(item.state, OperationState)
    }
    for name in ("First", "Second"):
        execution = states[name].execution
        assert execution.retry is not None and execution.retry.max_attempts == 3
        assert execution.timeout is not None and execution.timeout.seconds == 30
        assert execution.cache is not None and not execution.cache.shared
    with pytest.raises(dryv.AuthoringError):
        Retry(attempts=0)
    with pytest.raises(dryv.AuthoringError):
        Limit(requests=0, within=60, key=dryv.trusted("address"))
    with pytest.raises(dryv.AuthoringError, match="input index"):
        Once(key=-1, boundary="caller", retention=60)


def test_daily_schedule_reads_local_time_and_named_zone() -> None:
    state = daily_at("03:00", "Africa/Nairobi")
    assert (state.hour, state.minute, state.time_zone) == (3, 0, "Africa/Nairobi")
    with pytest.raises(dryv.AuthoringError, match="HH:MM"):
        daily_at("3am")
    with pytest.raises(dryv.AuthoringError, match="IANA"):
        daily_at("03:00", "+03:00")
    with pytest.raises(dryv.AuthoringError, match="hour"):
        daily_at("25:00")


def test_a_listener_input_needs_one_unambiguous_payload() -> None:
    group = dryv.Group("listeners")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Renamed")
    class Renamed(dryv.Schema):
        id = dryv.Field(text)

    @group.schema("Created")
    class Created(dryv.Schema):
        id = dryv.Field(text)

    renamed = dryv.Event(payload=Renamed)
    again = dryv.Event(payload=Renamed)
    created = dryv.Event(payload=Created)
    assert listener_input(renamed, again) is Renamed
    with pytest.raises(dryv.AuthoringError, match="different payloads"):
        listener_input(renamed, created)
    with pytest.raises(dryv.AuthoringError):
        listener_input()


def test_an_event_payload_cannot_carry_a_sensitive_field() -> None:
    group = dryv.Group("secrets")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Invitation")
    class Invitation(dryv.Schema):
        id = dryv.Field(text)
        token = dryv.Field(text).sensitive()

    with pytest.raises(dryv.AuthoringError, match="token"):
        require_secret_free(dryv.Event(payload=Invitation))


def test_failures_sharing_one_code_in_a_group_are_refused() -> None:
    group = dryv.Group("codes")
    with pytest.raises(dryv.AuthoringError, match="code"):
        group.failure("First", code="same")
        group.failure("Second", code="same")
        dryv.App("codes").groups(group).snapshot()


def test_the_effective_decisions_name_their_source_and_location() -> None:
    group = dryv.Group("report")
    text = group.property("Text", dryv.Property.string())

    class Request(dryv.Input):
        key = dryv.Field(text)

    operation = group.operation("Fetch", dryv.Operation(input=Request, output=text))
    operation.raw.use(Timeout(10))
    snapshot = dryv.App("report").groups(group).snapshot()
    decisions = explain_operation(snapshot, "report", "Fetch")
    timeout = next(item for item in decisions if item.aspect == "timeout")
    assert timeout.value == "10s" and timeout.source == "declared here"
    assert timeout.origin is not None
    with pytest.raises(dryv.AuthoringError, match="No operation"):
        explain_operation(snapshot, "report", "Missing")
