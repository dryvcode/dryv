"""Group and distinct reads lower to the canonical group_by and distinct."""

from typing import Any

import pytest
from dryv.author import dryv
from dryv.author.contracts.diagnostics import AuthoringError
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.contracts.semantic.definitions.queries import (
    Query,
    QueryAggregateSelection,
    QueryCountSelection,
)
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def _group() -> tuple[dryv.Group, Any, Any, Any, Any]:
    group = dryv.Group("grouping")
    Id = group.property("Id", dryv.Property.string.uuid())
    Text = group.property("Text", dryv.Property.string())
    Amount = group.property("Amount", dryv.Property.number.double())
    Total = group.property("Total", dryv.Property.number.int64().range(min=0))

    @group.schema("Entry", role=dryv.SchemaRole.ENTITY)
    class Entry(dryv.Schema):
        id = dryv.Field(Id)
        status = dryv.Field(Text)
        amount = dryv.Field(Amount)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("entries"))

    return group, Entry, Total, Amount, Text


def test_a_group_read_compiles_to_group_by_with_summaries() -> None:
    group, Entry, Total, Amount, _ = _group()
    group.read(
        "ByStatus",
        dryv.Read(Entry)
        .most(100)
        .group(
            Entry.status,
            entries=dryv.count(value=Total),
            largest=dryv.Max(of=Entry.amount, value=Amount),
        ),
    )
    ir = compile_ir(dryv.App("grouping").groups(group).snapshot())
    query = next(item for item in ir.queries.values() if isinstance(item, Query))
    assert query.group_by is not None and [c.field.field for c in query.group_by] == ["status"]
    assert isinstance(query.select["entries"], QueryCountSelection)
    assert query.select["entries"].path == []
    assert isinstance(query.select["largest"], QueryAggregateSelection)
    assert [item.code for item in validate_runtime_ir(ir).diagnostics] == []


def test_distinct_selects_the_fields_and_marks_the_read() -> None:
    group, Entry, _, _, _ = _group()
    group.read("Statuses", dryv.Read(Entry).most(100).distinct(Entry.status))
    ir = compile_ir(dryv.App("grouping").groups(group).snapshot())
    query = next(item for item in ir.queries.values() if isinstance(item, Query))
    assert query.distinct is True and list(query.select) == ["status"]
    assert [item.code for item in validate_runtime_ir(ir).diagnostics] == []


def test_a_summary_cannot_reach_a_relation() -> None:
    _, Entry, Total, _, _ = _group()
    with pytest.raises(AuthoringError, match="reaches a relation"):
        dryv.Read(Entry).most(100).group(
            Entry.status,
            entries=dryv.count(Entry.id, target=Entry, value=Total),
        )


def test_a_count_outside_a_group_needs_the_group_word() -> None:
    _, Entry, Total, _, _ = _group()

    @dryv.shape(source=Entry)
    class Row(dryv.Shape):
        entries = dryv.count(value=Total)

    with pytest.raises(AuthoringError, match="Read\\.group"):
        dryv.Read(Entry).most(100).select(Row)
