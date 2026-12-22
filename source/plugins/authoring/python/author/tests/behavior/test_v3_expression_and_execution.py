"""v3 builders: text and null probes, unknown outcome, retry growth, stream limits, schedules."""

from typing import Any, cast

import pytest

from dryv.author import dryv
from dryv.author.contracts import (
    DailyScheduleState,
    LogicalExpressionState,
    ProbeExpressionState,
    TextExpressionState,
    UnaryExpressionState,
)
from dryv.author.modules.behavior.behavior import (
    WebSocketFacet,
    daily_at,
    operation,
    retry_state,
    schedule,
    stream_limits_state,
)
from dryv.author.modules.behavior.expressions import expression as expr
from dryv.author.modules.behavior.settings import Cost, Expiry, Retry, StreamLimits


def test_probes_and_text_matches_lower_to_their_own_nodes() -> None:
    value = expr.context("value", "name")
    assert value.is_empty().node() == ProbeExpressionState("is-empty", value.node())
    assert value.exists().node() == ProbeExpressionState("exists", value.node())
    match = value.starts_with("ab").node()
    assert isinstance(match, TextExpressionState) and match.function == "starts-with"
    assert isinstance(value.contains("x").node(), TextExpressionState)
    assert isinstance(value.ends_with("x").node(), TextExpressionState)
    not_null = value.is_not_null().node()
    assert isinstance(not_null, UnaryExpressionState) and isinstance(
        not_null.value, ProbeExpressionState
    )
    assert isinstance(value.is_null().node(), ProbeExpressionState)
    assert isinstance((value.contains("a") | value.exists()).node(), LogicalExpressionState)


def test_unknown_outcome_is_kept_on_the_registered_expression() -> None:
    declared = expr.context("value").contains("a").unknown("true")
    assert declared.to_state().unknown == "true"
    assert expr.context("value").exists().to_state().unknown is None
    with pytest.raises(dryv.AuthoringError, match="false"):
        declared.unknown(cast(Any, "maybe"))


def test_retry_growth_ceiling_and_deadline() -> None:
    state = Retry(5, 1, growth="exponential", ceiling=30, deadline="call").state()
    assert state.growth == "exponential" and state.ceiling is not None
    assert state.ceiling.seconds == 30 and state.deadline == "call"
    assert retry_state(3, None).growth is None
    with pytest.raises(dryv.AuthoringError, match="need a backoff"):
        Retry(3, growth="fixed")
    with pytest.raises(dryv.AuthoringError, match="three attempts"):
        Retry(2, 1, growth="exponential")
    with pytest.raises(dryv.AuthoringError, match="shorter"):
        Retry(4, 10, ceiling=5)


def test_stream_limits_cost_and_expiry_reach_the_operation_state() -> None:
    declared = operation()
    declared.use(
        StreamLimits(
            message_bytes=4096,
            buffer=8,
            pressure="wait",
            resume=("cursor", "after"),
        ),
        Expiry(120),
        Cost("costly"),
    )
    state = declared.to_state()
    assert state.cost == "costly"
    assert state.execution.expiry is not None and state.execution.expiry.seconds == 120
    stream = state.execution.stream
    assert stream is not None and stream.resume is not None and stream.resume.cursor == "after"
    with pytest.raises(dryv.AuthoringError, match="needs a buffer"):
        stream_limits_state(pressure="fail")
    with pytest.raises(dryv.AuthoringError, match="positive"):
        stream_limits_state(messages=0)


def test_schedule_and_websocket_facet_options() -> None:
    facet = (
        schedule(daily_at("02:30", "Africa/Nairobi", skipped="skip", repeated="both"))
        .system()
        .overlap("skip")
        .missed("merge")
        .batch(500)
        .to_state()
    )
    assert facet.authority == "system" and facet.batch == 500
    assert isinstance(facet.schedule, DailyScheduleState)
    assert facet.schedule.skipped == "skip" and facet.schedule.repeated == "both"
    with pytest.raises(dryv.AuthoringError, match="batch"):
        schedule(daily_at("01:00")).batch(0)
    ws = WebSocketFacet("/terminals/{id}").recheck(30)
    recheck = ws.to_state().recheck
    assert recheck is not None and recheck.seconds == 30
