"""Short HTTP forms record every placement, and scopes nest."""

from dryv.author import HttpScope, dryv
from dryv.author.contracts import OperationState
from dryv.author.http import Http, RestOf, status


def test_placement_takes_the_address_then_what_is_written_then_the_remaining_fields() -> None:
    group = dryv.Group("placement")
    text = group.property("Text", dryv.Property.string())

    class Change(dryv.Input):
        report_id = dryv.Field(text)
        dry_run = dryv.Field(text)
        title = dryv.Field(text)

    operation = group.operation("Change", dryv.Operation(input=Change))
    facet = Http.patch("/reports/{report_id}").req(query=Change.dry_run, body=RestOf(Change))
    operation.facets(dryv.OperationFacets(http=facet))
    state = next(
        item.state
        for item in dryv.App("placement").groups(group).snapshot().declarations
        if item.name == "Change"
    )
    assert isinstance(state, OperationState) and state.facets.http is not None
    assert [item.source.kind for item in state.facets.http.inputs] == ["path", "query", "body"]


def test_a_child_scope_joins_paths_and_its_statuses_win() -> None:
    group = dryv.Group("nesting")
    missing = group.failure("Missing", code="missing")
    base = HttpScope("/v1", statuses=(dryv.map_failure(missing, status.NOT_FOUND),))
    child = base.child("/auth", statuses=(dryv.map_failure(missing, status.GONE),))
    assert child.root == "/v1/auth"
    assert [item.raw.status for item in child.statuses] == [410]


def test_streams_mark_the_named_input_and_the_output() -> None:
    group = dryv.Group("streaming")
    text = group.property("Text", dryv.Property.string())

    class Keys(dryv.Input):
        session = dryv.Field(text)
        keys = dryv.Field(text)

    operation = group.operation("Terminal", dryv.Operation(input=Keys, output=text))
    operation.streams(operation.input.field(Keys.keys), operation.output)
    state = next(
        item.state
        for item in dryv.App("streaming").groups(group).snapshot().declarations
        if item.name == "Terminal"
    )
    assert isinstance(state, OperationState) and state.output_stream
    assert [port.stream for port in state.inputs] == [None, True]


def test_a_revision_is_sent_as_the_etag_and_checked_as_if_match() -> None:
    from dryv.author.http import Etag, IfMatch, Request, Response

    group = dryv.Group("conditional")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Draft")
    class Draft(dryv.Schema):
        id = dryv.field(text)
        revision = dryv.field(text)

    class Save(dryv.Input):
        id = dryv.field(text)
        expected = dryv.field(text).optional()

    operation = group.operation("Save", dryv.Operation(input=Save, output=Draft))
    operation.facets(
        dryv.OperationFacets(
            http=Http.put(
                "/drafts/{id}",
                Request(headers=IfMatch(Save.expected)),
                Response(200, Draft, headers=Etag(Draft.revision)),
            )
        )
    )
    state = next(
        item.state
        for item in dryv.App("conditional").groups(group).snapshot().declarations
        if item.name == "Save"
    )
    assert isinstance(state, OperationState) and state.facets.http is not None
    assert sorted(item.source.kind for item in state.facets.http.inputs) == ["path", "precondition"]
    assert state.facets.http.outputs[0].response.entity_tag == "revision"
    assert state.facets.http.outputs[0].response.headers == ()


def test_a_download_names_its_file_field_name_and_type() -> None:
    from dryv.author.http import File, Response

    group = dryv.Group("download")
    text = group.property("Text", dryv.Property.string())
    data = group.property("Data", dryv.Property.file("application/pdf"))

    @group.schema("Export")
    class Export(dryv.Schema):
        bytes = dryv.field(data)
        name = dryv.field(text)
        kind = dryv.field(text)

    operation = group.operation("Download", dryv.Operation(output=Export))
    operation.facets(
        dryv.OperationFacets(
            http=Http.get(
                "/export",
                Response(
                    200,
                    Export,
                    file=File(Export.bytes, file_name=Export.name, content_type=Export.kind),
                ),
            )
        )
    )
    state = next(
        item.state
        for item in dryv.App("download").groups(group).snapshot().declarations
        if item.name == "Download"
    )
    assert isinstance(state, OperationState) and state.facets.http is not None
    response = state.facets.http.outputs[0].response
    assert response.file is not None
    assert (response.file.content, response.file.file_name, response.file.content_type) == (
        "bytes",
        "name",
        "kind",
    )
    assert response.representations == ()


def test_an_operation_answers_once_per_union_member() -> None:
    from dryv.author.http import Response

    group = dryv.Group("answers")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Draft")
    class Draft(dryv.Schema):
        id = dryv.field(text)

    @group.schema("Job")
    class Job(dryv.Schema):
        id = dryv.field(text)

    result = group.property(
        "Result",
        dryv.Property.union(
            discriminant="kind",
            members=(dryv.Variant("draft", Draft), dryv.Variant("job", Job)),
        ),
    )
    operation = group.operation("Export", dryv.Operation(output=result))
    operation.facets(
        dryv.OperationFacets(
            http=Http.post(
                "/export",
                Response.of(200, Draft, member="draft").or_(202, Job, member="job"),
            )
        )
    )
    state = next(
        item.state
        for item in dryv.App("answers").groups(group).snapshot().declarations
        if item.name == "Export"
    )
    assert isinstance(state, OperationState) and state.facets.http is not None
    assert [(item.member, item.response.status) for item in state.facets.http.outputs] == [
        ("draft", 200),
        ("job", 202),
    ]


def test_a_group_scope_gives_its_routes_placements_statuses_and_query_style() -> None:
    from dryv.author.http import DEEP, QueryStyle, Request, Response

    group = dryv.Group("scoped")
    text = group.property("Text", dryv.Property.string())

    class Send(dryv.Input):
        trace = dryv.field(text)
        note = dryv.field(text)

    operation = group.operation("Send", dryv.Operation(input=Send, output=text))
    group.scope.http(
        HttpScope(
            "/v1",
            input=Request(headers=Send.trace),
            success={"POST": 202},
            style=QueryStyle(objects=DEEP),
        )
    )
    operation.facets(
        dryv.OperationFacets(http=Http.post("/send", Request(body=Send.note), Response(text)))
    )
    state = next(
        item.state
        for item in dryv.App("scoped").groups(group).snapshot().declarations
        if item.name == "Send"
    )
    assert isinstance(state, OperationState) and state.facets.http is not None
    http = state.facets.http
    assert sorted(item.source.kind for item in http.inputs) == ["body", "header"]
    assert http.outputs[0].response.status == 202
    assert http.query_style is not None and http.query_style.objects == "deep"


def test_a_page_cursor_travels_in_a_link_header_when_the_scope_says_so() -> None:
    from dryv.author.http import LINK_HEADER, Response

    group = dryv.Group("paging")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Page")
    class Page(dryv.Schema):
        title = dryv.field(text)
        next = dryv.field(text).optional().cursor()

    operation = group.operation("List", dryv.Operation(output=Page))
    group.scope.http(HttpScope("/v1", paging=LINK_HEADER))
    operation.facets(dryv.OperationFacets(http=Http.get("/pages", Response(Page))))
    state = next(
        item.state
        for item in dryv.App("paging").groups(group).snapshot().declarations
        if item.name == "List"
    )
    assert isinstance(state, OperationState) and state.facets.http is not None
    assert state.facets.http.outputs[0].response.paging == "link-header"


def test_a_scope_names_the_policy_that_confirms_its_address_values() -> None:
    from dryv.author.http import Request

    group = dryv.Group("confirming")
    text = group.property("Text", dryv.Property.string())
    member = group.policy("Member", custom=True)

    class Open(dryv.Input):
        organization_id = dryv.field(text)
        note = dryv.field(text)

    operation = group.operation("Open", dryv.Operation(input=Open).requires(member))
    group.scope.http(
        HttpScope(
            "/organizations/{organization_id}",
            input=Request(path=Open.organization_id),
            confirms=member,
        )
    )
    operation.facets(
        dryv.OperationFacets(http=Http.post("/open/{organization_id}", Request(body=Open.note)))
    )
    state = next(
        item.state
        for item in dryv.App("confirming").groups(group).snapshot().declarations
        if item.name == "Open"
    )
    assert isinstance(state, OperationState) and state.facets.http is not None
    paths = [item.source for item in state.facets.http.inputs if item.source.kind == "path"]
    assert [item.confirmed_by is not None for item in paths] == [True]


def test_redirect_header_must_belong_to_the_selected_member() -> None:
    import pytest

    from dryv.author import AuthoringError
    from dryv.author.http import Response

    group = dryv.Group("answers")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Draft")
    class Draft(dryv.Schema):
        id = dryv.field(text)

    @group.schema("Job")
    class Job(dryv.Schema):
        id = dryv.field(text)

    result = group.property(
        "Result",
        dryv.Property.union(
            discriminant="kind",
            members=(dryv.Variant("draft", Draft), dryv.Variant("job", Job)),
        ),
    )
    operation = group.operation("Follow", dryv.Operation(output=result))
    operation.facets(
        dryv.OperationFacets(
            http=Http.get(
                "/follow",
                Response.of(200, Draft, member="draft").or_(307, location=Job.id, member="job"),
            )
        )
    )
    state = next(
        item.state
        for item in dryv.App("answers").groups(group).snapshot().declarations
        if item.name == "Follow"
    )
    assert isinstance(state, OperationState) and state.facets.http is not None
    redirect = state.facets.http.outputs[1].response
    assert redirect.representations == ()
    assert redirect.headers[0].field == "id"
    invalid = group.operation("Wrong", dryv.Operation(output=result))
    with pytest.raises(AuthoringError, match="union member"):
        invalid.facets(
            dryv.OperationFacets(
                http=Http.get(
                    "/wrong",
                    Response.of(200, Draft, member="draft").or_(
                        307, location=Draft.id, member="job"
                    ),
                )
            )
        )
        dryv.App("other").groups(group).snapshot()
