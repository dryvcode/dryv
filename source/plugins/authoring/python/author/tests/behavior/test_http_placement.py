"""Short HTTP forms record every placement, and scopes nest."""

from dryv.author import HttpScope, dryv
from dryv.author.contracts import OperationState
from dryv.author.http import Http, status


def test_placement_takes_the_address_then_what_is_written_then_the_method() -> None:
    group = dryv.Group("placement")
    text = group.property("Text", dryv.Property.string())

    class Change(dryv.Input):
        report_id = dryv.Field(text)
        dry_run = dryv.Field(text)
        title = dryv.Field(text)

    operation = group.operation("Change", dryv.Operation(input=Change))
    facet = Http.patch("/reports/{report_id}").place(operation.input, query=[Change.dry_run])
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
