"""Inline class facets, multi-kind facets and failure status maps (gaps 76 and 77, O02, H01, H03)."""

from typing import Any, cast

import pytest

from dryv.author import HttpScope, dryv
from dryv.author.contracts import OperationState
from dryv.author.http import Http, Request, status
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.interface.facets import OperationFacets
from dryv.author.operation import Operation


def _state(group: dryv.Group, name: str, app: str) -> OperationState:
    state = next(
        item.state
        for item in dryv.App(app).groups(group).snapshot().declarations
        if item.name == name
    )
    assert isinstance(state, OperationState)
    return state


def _group(app: str) -> tuple[dryv.Group, Any, Any]:
    group = dryv.Group(app)
    text = group.property("Text", dryv.Property.string())
    member = group.policy("Member", custom=True)

    class Open(dryv.Input):
        organization_id = dryv.field(text)
        note = dryv.field(text)

    return group, Open, member


def test_an_inline_class_facet_keeps_the_group_scope_confirmation() -> None:
    group, Open, member = _group("inline")
    group.scope.http(
        HttpScope(
            "/organizations/{organization_id}",
            input=Request(path=Open.organization_id),
            confirms=member,
        )
    )

    @group.operation
    class Inline(Operation):
        input = Open
        policies = (member,)
        facets = OperationFacets(http=Http.post("/open", Request(body=Open.note)))

    after = group.operation("After", dryv.Operation(input=Open).requires(member))
    after.facets(OperationFacets(http=Http.post("/open", Request(body=Open.note))))
    inline_http = _state(group, "Inline", "inline").facets.http
    after_http = _state(group, "After", "inline").facets.http
    assert inline_http is not None and after_http is not None
    assert [i.source.confirmed_by is not None for i in inline_http.inputs] == [
        i.source.confirmed_by is not None for i in after_http.inputs
    ]
    assert any(i.source.confirmed_by is not None for i in inline_http.inputs)


def test_a_nested_scope_supplies_placement_and_confirmation() -> None:
    group, Open, member = _group("nested")
    root = HttpScope("/v1").scope(
        "/organizations/{organization_id}", path=Open.organization_id, confirms=member
    )
    group.scope.http(root)
    assert root.root == "/v1/organizations/{organization_id}"
    operation = group.operation("Open", dryv.Operation(input=Open).requires(member))
    operation.facets(Http.post("/open", Request(body=Open.note)))
    http = _state(group, "Open", "nested").facets.http
    assert http is not None
    assert any(i.source.confirmed_by is not None for i in http.inputs)


def test_facets_accept_one_value_per_kind_and_refuse_repeats() -> None:
    both = OperationFacets.of(Http.get("/a"))
    assert both.http is not None
    with pytest.raises(AuthoringError, match="repeated"):
        OperationFacets.of(Http.get("/a"), Http.get("/b"))
    with pytest.raises(AuthoringError, match="Not an operation facet"):
        OperationFacets.of(cast(Any, "nope"))


def test_failure_statuses_accept_a_mapping_and_reject_bad_entries() -> None:
    group = dryv.Group("statuses")
    missing = group.failure("Missing", code="missing")
    scope = HttpScope("/v1", statuses={missing: 404})
    assert [item.raw.status for item in scope.statuses] == [404]
    child = scope.child("/x", statuses={missing: status.GONE})
    assert [item.raw.status for item in child.statuses] == [410]
    with pytest.raises(AuthoringError):
        HttpScope("/v1", statuses={missing: 99})
    with pytest.raises(AuthoringError):
        HttpScope("/v1", statuses={"Missing": 404})
