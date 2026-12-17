"""Condition trees in a read's filters: AllOf, AnyOf and Not."""

import pytest

from dryv.author import dryv
from dryv.author.contracts import (
    QueryAllOfState,
    QueryAnyOfState,
    QueryComparisonState,
    QueryNotState,
    QueryState,
)
from dryv.author.query import AllOf, AnyOf, Not


def _state() -> QueryState:
    group = dryv.Group("read_conditions")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Item")
    class Item(dryv.Schema):
        title = dryv.Field(text)
        owner = dryv.Field(text)

    class Search(dryv.Parameters):
        title = dryv.Parameter(text)

    group.read(
        "Found",
        dryv.Read(Item)
        .most(100)
        .params(Search)
        .select(Item.title)
        .where(
            lambda row, args: (
                AnyOf(
                    AllOf(
                        row.field(Item.title).contains(args.field(Search.title)),
                        row.field(Item.owner).starts(args.field(Search.title)),
                    ),
                    Not(row.field(Item.owner).not_equal(args.field(Search.title))),
                ),
            )
        ),
    )
    declaration = next(
        item.state
        for item in dryv.App("conditions").groups(group).snapshot().declarations
        if item.name == "Found"
    )
    assert isinstance(declaration, QueryState)
    return declaration


def test_conditions_nest_into_state_values() -> None:
    [root] = _state().where
    assert isinstance(root, QueryAnyOfState)
    first, second = root.items
    assert isinstance(first, QueryAllOfState)
    assert [item.operator for item in first.items if isinstance(item, QueryComparisonState)] == [
        "contains",
        "starts-with",
    ]
    assert isinstance(second, QueryNotState)


def test_an_empty_condition_group_is_refused() -> None:
    with pytest.raises(dryv.AuthoringError, match="at least one"):
        AllOf()
    with pytest.raises(dryv.AuthoringError, match="at least one"):
        AnyOf()
