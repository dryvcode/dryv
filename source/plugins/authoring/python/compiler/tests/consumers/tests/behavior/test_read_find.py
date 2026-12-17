"""A read derived from a FIND projection: one input field per operator."""

from typing import Any, cast

import pytest
from dryv.author import dryv
from dryv.author.contracts.diagnostics import AuthoringError
from dryv.author.find import BETWEEN, CONTAINS, EQUAL, IN
from dryv.author.operation import Operation
from dryv.author.projection import FIND, READ
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def test_find_derives_a_condition_and_an_optional_parameter_per_operator() -> None:
    group = dryv.Group("found")
    Text = group.property("Text", dryv.Property.string())
    Count = group.property("Count", dryv.Property.integer())
    Cursor = group.property("Cursor", dryv.Property.string())

    @group.schema("Draft", role=dryv.SchemaRole.ENTITY)
    class Draft(dryv.Schema):
        id = dryv.Field(Text)
        organization_id = dryv.Field(Text)
        title = dryv.Field(Text).find(filter=(EQUAL, CONTAINS))
        language = dryv.Field(Text).find(filter=(EQUAL,))
        size = dryv.Field(Count).find(filter=(BETWEEN,))
        status = dryv.Field(Text).find(filter=(IN,))

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("drafts").identity(cls.id))

    @group.projection(Draft)
    class DraftFind:
        purpose = FIND

    @group.projection(Draft)
    class DraftCard:
        purpose = READ

    assert list(DraftFind.__dryv_find__) == [  # type: ignore[attr-defined]
        "title",
        "title_contains",
        "language",
        "size_from",
        "size_to",
        "status_in",
    ]

    @group.schema("OrgPath")
    class OrgPath(dryv.Schema):
        organization_id = dryv.Field(Text)

    @group.schema("Paging")
    class Paging(dryv.Schema):
        limit = dryv.Field(Count).optional()
        after = dryv.Field(Cursor).optional()

    @group.schema("Page")
    class Page(dryv.Schema):
        items = dryv.Field(cast("Any", DraftCard)).array()
        next = dryv.Field(Cursor).optional()

    class Scope(dryv.Parameters):
        organization_id = dryv.Parameter(Text)
        limit = dryv.Parameter(Count, optional=True)
        after = dryv.Parameter(Cursor, optional=True)

    @group.operation
    class ListDrafts(Operation):
        input = (OrgPath, DraftFind, Paging)
        output = Page
        reads = (
            dryv.Read(Draft)
            .most(100)
            .params(Scope)
            .find(cast("Any", DraftFind))
            .where(
                lambda row, args: (
                    row.field(Draft.organization_id).equal(args.field(Scope.organization_id)),
                )
            )
            .order(lambda row: (row.field(Draft.id).order(),))
        )
        paging = dryv.Keyset(
            after=Paging.after, limit=Paging.limit, items=Page.items, next=Page.next, most=50
        )

    ir = compile_ir(dryv.App("found").groups(group).snapshot())
    query = ir.queries["found.ListDrafts"]
    assert set(query.parameters) == {  # type: ignore[union-attr]
        "organization_id",
        "limit",
        "after",
        "title",
        "title_contains",
        "language",
        "size_from",
        "size_to",
        "status_in",
    }
    assert len(query.where) == 7
    assert query.parameters["status_in"].array is True  # type: ignore[union-attr]  # type: ignore[union-attr]
    assert query.parameters["title"].absent == "skip"  # type: ignore[union-attr]
    assert [item.code for item in validate_runtime_ir(ir).diagnostics] == []


def test_find_needs_a_find_projection_of_the_read_schema() -> None:
    group = dryv.Group("found_bad")
    Text = group.property("Text", dryv.Property.string())

    @group.schema("Draft")
    class Draft(dryv.Schema):
        title = dryv.Field(Text)

    with pytest.raises(AuthoringError, match="FIND projection"):
        dryv.Read(Draft).most(100).find(Draft)


def test_in_takes_a_list_parameter_read_from_a_schema_input() -> None:
    group = dryv.Group("listed")
    Text = group.property("Text", dryv.Property.string())
    Id = group.property("Id", dryv.Property.string())

    @group.schema("Draft", role=dryv.SchemaRole.ENTITY)
    class Draft(dryv.Schema):
        id = dryv.Field(Id)
        status = dryv.Field(Text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("drafts").identity(cls.id))

    class Params(dryv.Parameters):
        status = dryv.Parameter(Text, optional=True, array=True)

    @group.schema("Filter")
    class Filter(dryv.Schema):
        status = dryv.Field(Text).array().optional()

    @group.schema("Row")
    class Row(dryv.Schema):
        id = dryv.Field(Id)

    Rows = group.read(
        "Rows",
        dryv.Read(Draft)
        .most(100)
        .params(Params)
        .where(lambda row, args: (row.field(Draft.status).is_in(args.field(Params.status)),))
        .select(Draft.id)
        .order(lambda row: (row.field(Draft.id).order(),)),
    )

    @group.schema("Result", query=Rows)
    class Result(dryv.Schema):
        pass

    ir = compile_ir(dryv.App("listed").groups(group).snapshot())
    query = ir.queries["listed.Rows"]
    assert query.parameters["status"].array is True  # type: ignore[union-attr]
    assert query.where[0].operator == "in"  # type: ignore[union-attr]


def test_absent_sets_what_the_derived_filters_do_when_not_sent() -> None:
    from dryv.author.absent import REQUIRE

    group = dryv.Group("absentfind")
    Text = group.property("Text", dryv.Property.string())

    @group.schema("Draft", role=dryv.SchemaRole.ENTITY)
    class Draft(dryv.Schema):
        id = dryv.Field(Text)
        title = dryv.Field(Text).find(filter=(EQUAL,))

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("drafts").identity(cls.id))

    @group.projection(Draft)
    class DraftFind:
        purpose = FIND

    read = dryv.Read(Draft).most(100).find(cast("Any", DraftFind)).absent(REQUIRE)
    group.read("Titles", read.select(Draft.id).order(lambda row: (row.field(Draft.id).order(),)))
    ir = compile_ir(dryv.App("absentfind").groups(group).snapshot())
    assert ir.queries["absentfind.Titles"].parameters["title"].absent == "require"  # type: ignore[union-attr]
