"""Round 4 wiring: retry state through scopes, new operation methods and exports, facet options."""

import pytest

from dryv.author import AuthoringError, dryv


def test_new_public_names_are_exported() -> None:
    for name in ("Expiry", "StreamLimits", "Cost", "stream_limits_state"):
        assert name in dryv.__all__, name
        assert getattr(dryv, name) is getattr(__import__("dryv.author", fromlist=[name]), name)
    for name in (
        "is_null",
        "is_empty",
        "exists",
        "contains",
        "starts_with",
        "ends_with",
        "unknown",
    ):
        assert hasattr(dryv.expression, name), name


def test_schedule_and_websocket_options_are_reachable() -> None:
    schedule = dryv.Schedule.daily(
        at="03:00", zone="Europe/London", skipped="skip", repeated="both"
    )
    schedule.system().overlap("skip").missed("merge").batch(10)
    state = schedule.raw.to_state()
    assert state.authority == "system" and state.batch == 10
    with pytest.raises(AuthoringError):
        dryv.Schedule.every(60).batch(0)
    dryv.WebSocket("/live").recheck(30)
