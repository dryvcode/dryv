"""v3 interface authoring: fluent settings, RPC names, schedules, input lists, path identity, relays."""

import pytest

from dryv.author import HttpScope, dryv
from dryv.author.access import AppAccess
from dryv.author.contracts import DailyScheduleState, OperationState
from dryv.author.http import Http, Request
from dryv.author.modules.behavior.settings import Cache, Retry
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.interface.facets import Rpc, Schedule


def _operation(group: dryv.Group, name: str, app: str) -> OperationState:
    state = next(
        item.state
        for item in dryv.App(app).groups(group).snapshot().declarations
        if item.name == name
    )
    assert isinstance(state, OperationState)
    return state


def test_fluent_settings_take_shared_values_or_keywords() -> None:
    group = dryv.Group("settings")
    shared = Retry(attempts=3, backoff=2)
    first = group.operation("First", dryv.Operation().retry(shared).cache(Cache(60)))
    second = group.operation("Second", dryv.Operation().use(shared))
    third = group.operation("Third", dryv.Operation().retry(max_attempts=2))
    assert first.raw.to_state().execution.retry == second.raw.to_state().execution.retry
    assert third.raw.to_state().execution.retry != second.raw.to_state().execution.retry
    with pytest.raises(AuthoringError, match="not both"):
        dryv.Operation().retry(shared, max_attempts=2)
    with pytest.raises(AuthoringError, match="needs"):
        dryv.Operation().limit()


def test_rpc_names_are_validated_and_namespaces_share_only_a_prefix() -> None:
    files = Rpc.namespace("files")
    assert files("write").raw.to_state().method == "files.write"
    with pytest.raises(AuthoringError, match="named twice"):
        files("write")
    with pytest.raises(AuthoringError):
        files("")
    with pytest.raises(AuthoringError, match="reserved"):
        Rpc("rpc.hidden")
    with pytest.raises(AuthoringError):
        Rpc("files..write")
    assert Rpc().raw.to_state().method is None


def test_a_daily_schedule_keeps_the_named_zone() -> None:
    state = Schedule.daily(at="03:00", zone="Africa/Nairobi").raw.to_state()
    assert isinstance(state.schedule, DailyScheduleState)
    assert state.schedule.time_zone == "Africa/Nairobi"
    with pytest.raises(AuthoringError):
        Schedule.daily(at="3am")


def test_an_ordered_schema_list_gives_ordered_input_ports_and_rejects_repeats() -> None:
    group = dryv.Group("lists")
    text = group.property("Text", dryv.Property.string())

    @group.schema
    class OrgPath(dryv.Schema):
        organization_id = dryv.field(text)

    @group.schema
    class Rename(dryv.Schema):
        name = dryv.field(text)

    @group.schema
    class Again(dryv.Schema):
        name = dryv.field(text)

    operation = dryv.Operation(input=[OrgPath, Rename])
    assert [port.ref.index for port in operation.input] == [0, 1]
    with pytest.raises(AuthoringError, match="appears in both"):
        dryv.Operation(input=[Rename, Again])
    with pytest.raises(AuthoringError, match="twice"):
        dryv.Operation(input=[Rename, Rename])


def test_a_path_field_needs_its_segment_in_the_joined_path() -> None:
    group = dryv.Group("paths")
    text = group.property("Text", dryv.Property.string())

    class Open(dryv.Input):
        organization_id = dryv.field(text)
        note = dryv.field(text)

    group.scope.http(HttpScope("/v1"))
    ok = group.operation("Ok", dryv.Operation(input=Open))
    ok.facets(
        Http.post("/orgs/{organization_id}", Request(path=Open.organization_id, body=Open.note))
    )
    assert _operation(group, "Ok", "paths").facets.http is not None

    other = dryv.Group("paths_missing")
    other_text = other.property("Text", dryv.Property.string())

    class Missing(dryv.Input):
        organization_id = dryv.field(other_text)
        note = dryv.field(other_text)

    bad = other.operation("Bad", dryv.Operation(input=Missing))
    with pytest.raises(AuthoringError, match=r"no .* segment"):
        bad.facets(Http.post("/orgs", Request(path=Missing.organization_id, body=Missing.note)))
        _operation(other, "Bad", "paths_missing")


def test_a_relay_lists_operations_and_requires_policies() -> None:
    daemon = dryv.App("daemon_app")
    group = dryv.Group("relayed")
    run = group.operation("Run", dryv.Operation())
    with pytest.raises(AuthoringError, match="must list its operations"):
        AppAccess(daemon, operations=(), relay=True)
    with pytest.raises(AuthoringError, match="requires policies"):
        AppAccess(daemon, operations=(run,), relay=True)
    with pytest.raises(AuthoringError, match="Only a relay takes"):
        AppAccess(daemon, operations=(run,), approvals="exact")


def test_named_operation_keeps_selection_tags() -> None:
    group = dryv.Group("identity")
    group.feature("Auth").operation("SignIn").tags("login").facets(Http.post("/login"))
    assert _operation(group, "SignIn", "api").tags == ("login",)
