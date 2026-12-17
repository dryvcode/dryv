"""Read envelopes use output field handles and do not alter operation contracts."""

from dryv.author import dryv
from dryv.author.contracts import OperationState


def test_read_envelope_uses_explicit_output_fields() -> None:
    group = dryv.Group("read_envelope")
    text = group.property("Text", dryv.Property.string())
    count_type = group.property("Count", dryv.Property.integer())

    @group.schema("Row")
    class Row(dryv.Schema):
        title = dryv.Field(text)

    @group.schema("Page")
    class Page(dryv.Schema):
        items = dryv.Field(Row).array()
        total = dryv.Field(count_type)

    query = group.read("Rows", dryv.Read(Row).most(100).select(Row.title))
    operation = group.operation("List", dryv.Operation(output=Page))
    operation.query(query, envelope=dryv.Read.Envelope(rows=Page.items, total=Page.total))
    state = next(
        item.state
        for item in dryv.App("envelope").groups(group).snapshot().declarations
        if item.name == "List"
    )
    assert isinstance(state, OperationState) and state.query is not None
    assert state.query.envelope == {"items": "rows", "total": "total"}
    assert len(state.outputs) == 1 and state.effects is None


def test_envelope_ownership_duplicates_and_failed_configuration_recovery() -> None:
    import pytest

    group = dryv.Group("envelope_ownership")
    text = group.property("Text", dryv.Property.string())
    count_type = group.property("Count", dryv.Property.integer())

    @group.schema("Row")
    class Row(dryv.Schema):
        title = dryv.Field(text)

    @group.schema("First")
    class First(dryv.Schema):
        items = dryv.Field(Row).array()
        count = dryv.Field(count_type).optional()

    @group.schema("Other")
    class Other(dryv.Schema):
        items = dryv.Field(Row).array()

    query = group.read("Rows", dryv.Read(Row).most(100).select(Row.title))
    operation = group.operation("List", dryv.Operation(output=First))
    operation.query(query, envelope=dryv.Read.Envelope(rows=First.items))
    app = dryv.App("envelope_ownership").groups(group)
    before = app.snapshot()
    with pytest.raises(dryv.AuthoringError, match="another output"):
        operation.query(query, envelope=dryv.Read.Envelope(rows=Other.items))
    assert app.snapshot() == before
    with pytest.raises(dryv.AuthoringError, match="Duplicate"):
        operation.query(query, envelope=dryv.Read.Envelope(total=First.count, limit=First.count))
    with pytest.raises(dryv.AuthoringError, match="at least one"):
        dryv.Read.Envelope()

    @group.schema("Stats")
    class Stats(dryv.Schema):
        total = dryv.Field(count_type)

    stats = group.operation("Stats", dryv.Operation(output=Stats))
    stats.query(query, envelope=dryv.Read.Envelope(total=Stats.total))
    assert app.snapshot() == app.snapshot()
