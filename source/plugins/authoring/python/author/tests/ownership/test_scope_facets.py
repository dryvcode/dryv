"""Scope facets remain configuration and survive snapshot-local storage defaults."""

import pytest

from dryv.author import AppFacets, HttpScope, dryv
from dryv.author.app import Facets
from dryv.author.contracts import ApplicationState
from dryv.author.http import Scope


def test_public_scopes_preserve_http_and_storage_without_granting_access() -> None:
    class Database(dryv.Stores):
        main = dryv.Store("main")

    group = dryv.Group("domain").facets(
        dryv.GroupFacets(
            http=Scope("/domain"),
            storage=dryv.StorageScope(namespace="domain"),
        )
    )
    app = dryv.App("api").groups(group).stores(Database).facets(Facets(http=Scope("/api")))
    captured = app.snapshot()
    state = captured.groups[0].state
    assert state.facets is not None and state.facets.http is not None
    assert state.facets.http.root == "/domain"
    assert state.facets.storage is not None and state.facets.storage.namespace == "domain"
    assert state.facets.storage.store is not None
    application = captured.root_applications[0].state
    assert isinstance(application, ApplicationState)
    assert application.facets is not None and application.facets.http is not None
    assert application.facets.http.root == "/api"
    assert not application.stores and not application.provides and not application.policies
    assert app.snapshot() == captured
    group.facets(dryv.GroupFacets())
    app.facets(Facets())
    fresh = app.snapshot()
    state = fresh.groups[0].state
    assert state.facets is not None and state.facets.http is None
    assert fresh.root_applications[0].state.facets is None


@pytest.mark.parametrize(
    "root", ["", "relative", "/trailing/", "/bad?query", "/bad#fragment", "/a//b"]
)
def test_http_scope_rejects_invalid_roots(root: str) -> None:
    with pytest.raises(dryv.AuthoringError, match="HTTP scope"):
        Scope(root)


@pytest.mark.parametrize("storage", [None, dryv.StorageScope(namespace="domain")])
def test_http_scope_survives_without_a_composed_store(storage: dryv.StorageScope | None) -> None:
    group = dryv.Group("scope_only").facets(dryv.GroupFacets(http=Scope("/"), storage=storage))
    app = dryv.App("scope_only").groups(group)
    state = app.snapshot().groups[0].state
    assert state.facets is not None and state.facets.http is not None
    assert state.facets.http.root == "/"
    assert (state.facets.storage is None) == (storage is None)
    assert not app.snapshot().stores


def test_domain_and_facade_scope_contracts_are_identical() -> None:
    assert Scope is dryv.HttpScope is HttpScope
    assert Facets is dryv.AppFacets is AppFacets
