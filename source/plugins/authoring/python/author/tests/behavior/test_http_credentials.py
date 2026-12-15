"""Every HTTP scope restricts the credentials a route may accept."""

from __future__ import annotations

import pytest

from dryv.author import dryv
from dryv.author.contracts import AuthorState, HttpCredentialState, OperationState
from dryv.author.http import Bearer, Cookie, Http


def credentials(state: AuthorState) -> tuple[HttpCredentialState, ...]:
    operation = next(
        item.state for item in state.declarations if isinstance(item.state, OperationState)
    )
    assert operation.facets.http is not None
    return operation.facets.http.auth or ()


def test_application_auth_is_inherited_and_isolated_between_snapshots() -> None:
    session = Cookie("session", maxage=3600)
    shared = dryv.Group("shared")
    shared.feature("Profiles").operation("Read", dryv.Operation()).facets(
        dryv.OperationFacets(http=Http.get("/read"))
    )
    browser = dryv.App("browser").groups(shared)
    client = dryv.App("client").groups(shared)
    browser.facets(dryv.AppFacets(http=dryv.HttpScope("/", auth=(session,))))
    client.facets(dryv.AppFacets(http=dryv.HttpScope("/", auth=(Bearer(),))))
    first = browser.snapshot()
    assert credentials(first) == (session.state,)
    assert credentials(client.snapshot()) == (Bearer().state,)
    assert credentials(first) == credentials(browser.snapshot())
    with pytest.raises(dryv.AuthoringError, match=r"shared.Read.*browser.*client"):
        dryv.Project("both").apps(client, browser).snapshot()


def test_shared_operations_may_choose_an_explicit_common_subset() -> None:
    session = Cookie("session")
    shared = dryv.Group("shared")
    shared.feature("Profiles").operation("Read", dryv.Operation()).facets(
        dryv.OperationFacets(http=Http.get("/read").auth(session))
    )
    first = dryv.App("first").groups(shared)
    second = dryv.App("second").groups(shared)
    first.facets(dryv.AppFacets(http=dryv.HttpScope("/", auth=(session, Bearer()))))
    second.facets(dryv.AppFacets(http=dryv.HttpScope("/", auth=(session,))))
    project = dryv.Project("both").apps(first, second)
    assert credentials(project.snapshot()) == (session.state,)
    second.facets(dryv.AppFacets(http=dryv.HttpScope("/", auth=(Bearer(),))))
    with pytest.raises(dryv.AuthoringError, match="credentials"):
        project.snapshot()


def test_groups_cannot_widen_the_application_or_a_parent_group() -> None:
    session = Cookie("session")
    parent = dryv.Group("teams")
    child = dryv.Group("members").parent(parent)
    child.feature("Roster").operation("List", dryv.Operation()).facets(
        dryv.OperationFacets(http=Http.get("/list"))
    )
    app = dryv.App("service").groups(parent, child)
    app.facets(dryv.AppFacets(http=dryv.HttpScope("/", auth=(session, Bearer()))))
    parent.facets(dryv.GroupFacets(http=dryv.HttpScope("/teams", auth=(session,))))
    assert credentials(app.snapshot()) == (session.state,)
    child.facets(dryv.GroupFacets(http=dryv.HttpScope("/members", auth=(Bearer(),))))
    with pytest.raises(dryv.AuthoringError, match="credentials"):
        app.snapshot()
    child.facets(dryv.GroupFacets(http=dryv.HttpScope("/members")))
    app.facets(dryv.AppFacets(http=dryv.HttpScope("/", auth=(Bearer(),))))
    with pytest.raises(dryv.AuthoringError, match="credentials"):
        app.snapshot()
