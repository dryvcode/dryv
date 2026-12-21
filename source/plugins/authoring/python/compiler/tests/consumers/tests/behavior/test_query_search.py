"""The two authors must describe the same search, including every bucket and order."""

from enum import Enum
from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.access import StoreAccess
from dryv.author.query import Parameter, Parameters
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from tests.support.compilation import typescript_example


def test_ranked_read_parity(tmp_path: Path) -> None:
    class Sort(Enum):
        RELEVANCE = "relevance"
        NAME = "name"

    class Database(dryv.Stores):
        main = dryv.Store("main")

    group = dryv.Group("search")
    text = group.property("Text", dryv.Property.string())
    count_value = group.property("Count", dryv.Property.integer())
    sort_value = group.property("Sort", dryv.Property.enum(Sort))

    @group.schema("Item", role=dryv.SchemaRole.ENTITY)
    class Item(dryv.Schema):
        id = dryv.Field(text)
        title = dryv.Field(text)
        body = dryv.Field(text)
        kind = dryv.Field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("items").identity(cls.id))

    class Params(Parameters):
        q = Parameter(text, optional=True)
        sort = Parameter(sort_value)
        limit = Parameter(count_value)
        after = Parameter(text, optional=True)

    @group.schema("Search")
    class Search(dryv.Schema):
        q = dryv.Field(text).optional()
        sort = dryv.Field(sort_value)
        limit = dryv.Field(count_value)
        after = dryv.Field(text).optional()

    find = group.read(
        "Find",
        dryv.Read(Item)
        .params(Params)
        .select(Item.id, Item.title)
        .full_text(
            Params.q,
            Item.title,
            Item.body,
            facets={"kinds": Item.kind},
            sort=Params.sort,
            orders=lambda row: {
                "relevance": row.relevance(),
                "name": row.field(Item.title).order(),
            },
        )
        .keyset(limit=Params.limit, after=Params.after, maximum=50),
    )

    @group.schema("Hit", query=find)
    class Hit(dryv.Schema):
        pass

    @group.schema("Bucket")
    class Bucket(dryv.Schema):
        value = dryv.Field(text)
        count = dryv.Field(count_value)

    @group.schema("Facets")
    class Facets(dryv.Schema):
        kinds = dryv.Field(Bucket).array()

    @group.schema("Results")
    class Results(dryv.Schema):
        rows = dryv.Field(Hit).array()
        total = dryv.Field(count_value)
        next = dryv.Field(text).optional()
        counts = dryv.Field(Facets)

    search = dryv.Operation(input=Search, output=Results)
    search.query(
        find,
        dryv.bind(Params.q, search.input.field(Search.q)),
        dryv.bind(Params.sort, search.input.field(Search.sort)),
        dryv.bind(Params.limit, search.input.field(Search.limit)),
        dryv.bind(Params.after, search.input.field(Search.after)),
        envelope=dryv.Read.Envelope(
            rows=Results.rows, total=Results.total, next=Results.next, facets=Results.counts
        ),
    )
    endpoint = group.feature("Reads").operation("SearchItems", search)
    app = (
        dryv.App("search")
        .groups(group)
        .stores(Database)
        .provides(endpoint)
        .access(StoreAccess(read=True))
    )
    actual = compile_ir(app.snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "querysearch")
    )


def test_search_rejects_empty_repeated_or_unrelated_declarations() -> None:
    group = dryv.Group("scope")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Item")
    class Item(dryv.Schema):
        title = dryv.Field(text)

    class Params(Parameters):
        q = Parameter(text)

    class Other(Parameters):
        q = Parameter(text)

    read = dryv.Read(Item).most(100).params(Params)
    with pytest.raises(dryv.AuthoringError, match="at least one field"):
        read.full_text(Params.q)
    with pytest.raises(dryv.AuthoringError, match="another declaration"):
        read.full_text(Other.q, Item.title)
    with pytest.raises(dryv.AuthoringError, match="together"):
        read.full_text(Params.q, Item.title, sort=Params.q)
    read.full_text(Params.q, Item.title)
    with pytest.raises(dryv.AuthoringError, match="only once"):
        read.full_text(Params.q, Item.title)
