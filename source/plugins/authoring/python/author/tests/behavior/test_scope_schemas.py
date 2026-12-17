"""A scope names the schema of its address values; each operation lists that same schema."""

import pytest

from dryv.author import HttpScope, dryv
from dryv.author.contracts import OperationState
from dryv.author.contracts.diagnostics import AuthoringError
from dryv.author.http import Http, RestOf
from dryv.author.operation import Operation


def _group(name: str) -> tuple[dryv.Group, type, type, HttpScope]:
    group = dryv.Group(name)
    text = group.property("Text", dryv.Property.string())

    @group.schema("OrgPath")
    class OrgPath(dryv.Schema):
        organization_id = dryv.Field(text)

    @group.schema("Draft")
    class Draft(dryv.Schema):
        title = dryv.Field(text)

    return (
        group,
        OrgPath,
        Draft,
        HttpScope("/v1").child("/organizations/{organization_id}", path=OrgPath),
    )


def test_an_operation_that_lists_the_scope_schema_inherits_its_placement() -> None:
    group, OrgPath, Draft, scope = _group("scoped")

    @group.operation
    class Save(Operation):
        input = (OrgPath, Draft)
        output = Draft
        facets = dryv.OperationFacets(
            http=Http.post("/drafts").req(body=RestOf(Draft)).scope(scope)
        )

    state = next(
        item.state
        for item in dryv.App("scoped").groups(group).snapshot().declarations
        if item.name == "Save"
    )
    assert isinstance(state, OperationState) and state.facets.http is not None
    assert [item.source.kind for item in state.facets.http.inputs] == ["path", "body"]


def test_an_operation_that_does_not_list_the_scope_schema_is_refused() -> None:
    group, _, Draft, scope = _group("unlisted")

    @group.schema("Other")
    class Other(dryv.Schema):
        organization_id = dryv.Field(group.property("Id", dryv.Property.string()))

    with pytest.raises(AuthoringError, match=r"ir\.http\.inherited_field_unknown"):

        @group.operation
        class Save(Operation):
            input = (Other, Draft)
            output = Draft
            facets = dryv.OperationFacets(
                http=Http.post("/drafts").req(body=RestOf(Draft)).scope(scope)
            )


def test_placements_are_keywords_or_input_not_both() -> None:
    _, OrgPath, _, _ = _group("both")
    from dryv.author.http import Request

    with pytest.raises(AuthoringError, match="not both"):
        HttpScope("/v1").child("/x", path=OrgPath, input=Request(path=OrgPath))
