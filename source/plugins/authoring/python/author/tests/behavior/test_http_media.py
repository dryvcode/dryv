"""Media types, dropped fields, bodiless answers and a query rest are written on Req and Res."""

from typing import Any

import pytest

from dryv.author import AuthoringError, dryv
from dryv.author.contracts import OperationState
from dryv.author.http import Http, RestOf
from dryv.author.http.io import CSV, JSON, XML, Req, Res


def build(make: Any) -> OperationState:
    group = dryv.Group("media")
    text = group.property("Text", dryv.Property.string())

    class Search(dryv.Input):
        term = dryv.Field(text)
        page = dryv.Field(text)

    @group.schema("Hit")
    class Hit(dryv.Schema):
        id = dryv.field(text)
        secret = dryv.field(text)

    operation = group.operation("Search", dryv.Operation(input=Search, output=Hit))
    operation.facets(dryv.OperationFacets(http=make(Search, Hit)))
    state = next(
        item.state
        for item in dryv.App("media").groups(group).snapshot().declarations
        if item.name == "Search"
    )
    assert isinstance(state, OperationState)
    return state


def test_a_response_names_its_media_types_and_drops_fields() -> None:
    state = build(
        lambda search, hit: Http.post(
            "/s",
            Req(query=search.page, body=RestOf(search)),
            Res(200, hit, media=(JSON, CSV), drop=(hit.secret,)),
        )
    )
    http = state.facets.http
    assert http is not None
    kinds = [item.kind for item in http.outputs[0].response.representations]
    assert kinds == ["json", "csv"]
    assert http.outputs[0].response.exclude


def test_a_request_body_has_one_media_type() -> None:
    state = build(
        lambda search, hit: Http.post("/s", Req(body=RestOf(search), media=XML), Res(200, hit))
    )
    http = state.facets.http
    assert http is not None
    body = [item for item in http.inputs if item.source.kind == "body"]
    assert body and body[0].source.representation is not None
    assert body[0].source.representation.kind == "xml"


def test_a_status_without_a_schema_sends_no_body_for_204() -> None:
    state = build(lambda search, hit: Http.delete("/s/{term}", Req(query=RestOf(search)), Res(204)))
    http = state.facets.http
    assert http is not None
    assert http.outputs[0].response.representations == ()


def test_a_redirect_without_a_schema_sends_no_body() -> None:
    state = build(
        lambda search, hit: Http.get("/s", Req(query=RestOf(search)), Res(303, location=hit.id))
    )
    http = state.facets.http
    assert http is not None
    response = http.outputs[0].response
    assert response.status == 303
    assert response.representations == ()
    assert [(item.name, item.field) for item in response.headers] == [("Location", "id")]


def test_the_rest_of_the_input_goes_to_the_query_string() -> None:
    state = build(lambda search, hit: Http.get("/s", Req(query=RestOf(search)), Res(200, hit)))
    http = state.facets.http
    assert http is not None
    assert [item.source.kind for item in http.inputs] == ["query-object"]


def test_a_field_in_both_rests_is_refused() -> None:
    with pytest.raises(AuthoringError, match="both"):
        build(
            lambda search, hit: Http.post(
                "/s", Req(query=RestOf(search), body=RestOf(search)), Res(200, hit)
            )
        )
