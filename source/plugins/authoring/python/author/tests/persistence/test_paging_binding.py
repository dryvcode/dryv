"""B03, O03, O04: a partial Keyset is completed per consumer; incomplete ones cannot attach."""

from typing import Any

import pytest

from dryv.author import dryv
from dryv.author.modules.persistence.paging import apply_paging, operation_paging


def _schemas() -> tuple[Any, Any, Any]:
    group = dryv.Group("paging_binding")
    text = group.property("Text", dryv.Property.string())
    number = group.property("Number", dryv.Property.integer())

    @group.schema("Row")
    class Row(dryv.Schema):
        id = dryv.Field(text)

    @group.schema("Paging")
    class Paging(dryv.Schema):
        after = dryv.Field(text).optional()
        limit = dryv.Field(number).optional()

    @group.schema("Page")
    class Page(dryv.Schema):
        items = dryv.Field(Row).array()
        next_cursor = dryv.Field(text).nullable()

    return Row, Paging, Page


def test_partial_keyset_completes_per_consumer() -> None:
    _, Paging, Page = _schemas()
    shared = dryv.Keyset(default=50, most=100)
    one = shared(after=Paging.after, limit=Paging.limit, items=Page.items, next=Page.next_cursor)
    assert one.most == 100 and one.default == 50 and shared.after is None
    assert one.complete() is one


def test_incomplete_keyset_cannot_attach() -> None:
    _, Paging, _ = _schemas()
    partial = dryv.Keyset(after=Paging.after, limit=Paging.limit, default=50, most=100)
    with pytest.raises(dryv.AuthoringError, match="incomplete"):
        operation_paging(partial)
    with pytest.raises(dryv.AuthoringError, match="incomplete"):
        apply_paging(partial, dryv.Read(Paging))


def test_bound_role_cannot_change() -> None:
    _, Paging, Page = _schemas()
    base = dryv.Keyset(after=Paging.after, limit=Paging.limit, most=10)
    with pytest.raises(dryv.AuthoringError, match="already bound"):
        base(after=Paging.after, items=Page.items, next=Page.next_cursor)


def test_inference_needs_a_unique_role() -> None:
    _, Paging, Page = _schemas()
    complete = dryv.Keyset(most=100)(input=Paging, output=Page)
    assert complete.after is not None and complete.next is not None
    with pytest.raises(dryv.AuthoringError):
        dryv.Keyset(most=100)(input=Page)
