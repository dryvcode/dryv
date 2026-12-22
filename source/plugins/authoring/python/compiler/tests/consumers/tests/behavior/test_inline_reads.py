"""A class operation writes its read inline; parameters bind to input fields by name."""

from typing import Any, ClassVar

import pytest
from dryv.author import dryv
from dryv.author.contracts.diagnostics import AuthoringError
from dryv.author.operation import Operation
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def _group(name: str) -> tuple[dryv.Group, Any, Any, Any]:
    group = dryv.Group(name)
    Text = group.property("Text", dryv.Property.string())
    Count = group.property("Count", dryv.Property.integer())
    Cursor = group.property("Cursor", dryv.Property.string())

    @group.schema("Draft", role=dryv.SchemaRole.ENTITY)
    class Draft(dryv.Schema):
        id = dryv.Field(Text)
        title = dryv.Field(Text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("drafts").identity(cls.id))

    return group, Draft, Text, (Count, Cursor)


def _params(Text: Any, Count: Any, Cursor: Any) -> type[dryv.Parameters]:
    class Search(dryv.Parameters):
        title = dryv.Parameter(Text, optional=True, absent="skip")
        limit = dryv.Parameter(Count, optional=True)
        after = dryv.Parameter(Cursor, optional=True)

    return Search


def test_a_keyset_operation_binds_by_name_and_maps_the_page() -> None:
    group, Draft, Text, (Count, Cursor) = _group("inline_keyset")
    Search = _params(Text, Count, Cursor)

    Rows = group.read(
        "Rows",
        dryv.Read(Draft)
        .most(100)
        .params(Search)
        .select(Draft.id)
        .where(lambda row, args: (row.field(Draft.title).equal(args.field(Search.title)),))
        .order(lambda row: (row.field(Draft.id).order(),)),
    )

    @group.schema("Row", query=Rows)
    class Row(dryv.Schema):
        pass

    class Paging(dryv.Schema):
        limit = dryv.Field(Count).optional()
        after = dryv.Field(Cursor).optional()

    class Filter(dryv.Schema):
        title = dryv.Field(Text).optional()

    @group.schema("Page")
    class Page(dryv.Schema):
        items = dryv.Field(Row).array()
        next = dryv.Field(Cursor).optional()

    group.schema("Paging")(Paging)
    group.schema("Filter")(Filter)

    @group.operation
    class ListDrafts(Operation):
        input = (Filter, Paging)
        output = Page
        reads = Rows
        paging = dryv.Keyset(
            after=Paging.after, limit=Paging.limit, items=Page.items, next=Page.next,
            default=20, most=100,
        )  # fmt: skip

    ir = compile_ir(dryv.App("inline_keyset").groups(group).snapshot())
    query = ir.queries["inline_keyset.Rows"]
    assert query.keyset is not None  # type: ignore[union-attr]
    assert (query.keyset.default_limit, query.keyset.max_limit) == (20, 100)  # type: ignore[union-attr]
    binding = ir.operations["inline_keyset.ListDrafts"].query
    assert binding is not None and set(binding.parameters) == {"title", "limit", "after"}
    assert binding.envelope == {"items": "rows", "next": "next"}
    assert [item.code for item in validate_runtime_ir(ir).diagnostics] == []


def test_a_parameter_with_no_input_field_or_another_type_is_an_error() -> None:
    group, Draft, Text, (Count, _) = _group("inline_missing")

    class Search(dryv.Parameters):
        title = dryv.Parameter(Text)

    @group.schema("Counted")
    class Counted(dryv.Schema):
        title = dryv.Field(Count)

    @group.schema("Named")
    class Named(dryv.Schema):
        name = dryv.Field(Text)

    read = group.read("Rows", dryv.Read(Draft).most(100).params(Search).select(Draft.id))

    with pytest.raises(AuthoringError, match="different types"):

        @group.operation
        class Mistyped(Operation):
            input = Counted
            output = Draft
            reads = read

    with pytest.raises(AuthoringError, match="no input field of the same name"):

        @group.operation
        class Missing(Operation):
            input = Named
            output = Draft
            reads = read


def test_a_bare_read_returns_the_projection_the_operation_pages() -> None:
    from dryv.author.projection import READ

    group, Draft, Text, (Count, Cursor) = _group("inline_bare")
    Search = _params(Text, Count, Cursor)

    @group.projection(Draft)
    class DraftCard:
        purpose = READ

    @group.schema("Paging")
    class Paging(dryv.Schema):
        limit = dryv.Field(Count).optional()
        after = dryv.Field(Cursor).optional()

    @group.schema("Filter")
    class Filter(dryv.Schema):
        title = dryv.Field(Text).optional()

    @group.schema("Page")
    class Page(dryv.Schema):
        items = dryv.Field(DraftCard).array()
        next = dryv.Field(Cursor).optional()

    @group.operation
    class ListCards(Operation):
        input = (Filter, Paging)
        output = Page
        reads = (
            dryv.Read(Draft)
            .most(100)
            .params(Search)
            .where(lambda row, args: (row.field(Draft.title).equal(args.field(Search.title)),))
            .order(lambda row: (row.field(Draft.id).order(),))
        )
        paging = dryv.Keyset(
            after=Paging.after, limit=Paging.limit, items=Page.items, next=Page.next, most=50
        )

    ir = compile_ir(dryv.App("inline_bare").groups(group).snapshot())
    query = ir.queries["inline_bare.ListCards"]
    assert set(query.select) == {"id", "title"}  # type: ignore[union-attr]
    assert [item.code for item in validate_runtime_ir(ir).diagnostics] == []


def test_a_bare_read_without_projection_rows_is_an_error() -> None:
    group, Draft, _, _ = _group("inline_plain")
    with pytest.raises(AuthoringError, match="projection"):

        @group.operation
        class Plain(Operation):
            input = Draft
            output = Draft
            reads = dryv.Read(Draft).most(100)


def test_a_style_checks_its_bounds() -> None:
    _, Draft, _, _ = _group("inline_rules")
    with pytest.raises(AuthoringError, match="at most most"):
        dryv.Keyset(
            after=Draft.title,  # type: ignore[arg-type]
            limit=Draft.title,  # type: ignore[arg-type]
            items=Draft.title,  # type: ignore[arg-type]
            next=Draft.title,  # type: ignore[arg-type]
            default=9,
            most=5,
        )


def test_an_offset_style_on_an_abstract_base_pages_each_child() -> None:
    group, Draft, _, (Count, _) = _group("inline_offset")

    class Search(dryv.Parameters):
        limit = dryv.Parameter(Count, optional=True)
        offset = dryv.Parameter(Count)

    Rows = group.read(
        "Rows",
        dryv.Read(Draft)
        .most(100)
        .params(Search)
        .select(Draft.id)
        .order(lambda row: (row.field(Draft.id).order(),)),
    )

    @group.schema("Row", query=Rows)
    class Row(dryv.Schema):
        pass

    @group.schema("Paging")
    class Paging(dryv.Schema):
        limit = dryv.Field(Count).optional()
        offset = dryv.Field(Count)

    @group.schema("Page")
    class Page(dryv.Schema):
        items = dryv.Field(Row).array()
        total = dryv.Field(Count)
        size = dryv.Field(Count)
        start = dryv.Field(Count)

    @group.operation
    class Listed(Operation, abstract=True):
        paging = dryv.Offset(
            offset=Paging.offset, limit=Paging.limit, items=Page.items, total=Page.total,
            echo_limit=Page.size,
            echo_offset=Page.start,
            default=10, most=50,
        )  # fmt: skip

    @group.operation
    class ListRows(Listed):
        input = Paging
        output = Page
        reads = Rows

    ir = compile_ir(dryv.App("inline_offset").groups(group).snapshot())
    page = ir.queries["inline_offset.Rows"].page  # type: ignore[union-attr]
    assert page is not None and (page.default_limit, page.max_limit) == (10, 50)
    binding = ir.operations["inline_offset.ListRows"].query
    assert binding is not None and binding.envelope == {
        "items": "rows",
        "total": "total",
        "size": "limit",
        "start": "offset",
    }
    assert [item.code for item in validate_runtime_ir(ir).diagnostics] == []


def test_a_pages_style_pages_by_number_with_its_own_totals() -> None:
    group, Draft, _, (Count, _) = _group("inline_pages")

    class Search(dryv.Parameters):
        page = dryv.Parameter(Count, optional=True)
        size = dryv.Parameter(Count, optional=True)

    Rows = group.read(
        "Rows",
        dryv.Read(Draft)
        .most(100)
        .params(Search)
        .select(Draft.id)
        .order(lambda row: (row.field(Draft.id).order(),)),
    )

    @group.schema("Row", query=Rows)
    class Row(dryv.Schema):
        pass

    @group.schema("Paging")
    class Paging(dryv.Schema):
        page = dryv.Field(Count).optional()
        size = dryv.Field(Count).optional()

    @group.schema("Page")
    class Page(dryv.Schema):
        items = dryv.Field(Row).array()
        total = dryv.Field(Count)
        pages = dryv.Field(Count)
        number = dryv.Field(Count)
        per_page = dryv.Field(Count)

    @group.operation
    class ListRows(Operation):
        input = Paging
        output = Page
        reads = Rows
        paging = dryv.Pages(
            page=Paging.page, size=Paging.size, items=Page.items, total=Page.total,
            pages=Page.pages, echo_page=Page.number, echo_size=Page.per_page,
            default=20, most=100,
        )  # fmt: skip

    ir = compile_ir(dryv.App("inline_pages").groups(group).snapshot())
    pages = ir.queries["inline_pages.Rows"].pages  # type: ignore[union-attr]
    assert pages is not None and (pages.page, pages.size, pages.default_size) == (
        "page",
        "size",
        20,
    )
    binding = ir.operations["inline_pages.ListRows"].query
    assert binding is not None and binding.envelope == {
        "items": "rows",
        "total": "total",
        "pages": "pages",
        "number": "page",
        "per_page": "size",
    }
    assert [item.code for item in validate_runtime_ir(ir).diagnostics] == []


def test_a_read_may_let_the_caller_sort_and_select() -> None:
    group, Draft, Text, _ = _group("inline_dynamic")

    class Search(dryv.Parameters):
        sort = dryv.Parameter(Text, optional=True)
        select = dryv.Parameter(Text, optional=True, array=True)

    Rows = group.read(
        "Rows",
        dryv.Read(Draft)
        .most(100)
        .params(Search)
        .select(Draft.id, Draft.title)
        .order(lambda row: (row.field(Draft.id).order(),))
        .dynamic(
            sort=(Search.sort, (Draft.id, Draft.title)),
            select=(Search.select, (Draft.id, Draft.title)),
        ),
    )

    @group.schema("Row", query=Rows)
    class Row(dryv.Schema):
        pass

    @group.schema("Shape")
    class Shape(dryv.Schema):
        sort = dryv.Field(Text).optional()
        select = dryv.Field(Text).array().optional()

    @group.operation
    class ListRows(Operation):
        input = Shape
        output: ClassVar[Any] = [Row]
        reads = Rows

    ir = compile_ir(dryv.App("inline_dynamic").groups(group).snapshot())
    dynamic = ir.queries["inline_dynamic.Rows"].dynamic  # type: ignore[union-attr]
    assert dynamic is not None and dynamic.sort is not None and dynamic.select is not None
    assert dynamic.sort.parameter == "sort"
    assert [item.field for item in dynamic.select.fields] == ["id", "title"]
    assert [item.code for item in validate_runtime_ir(ir).diagnostics] == []


def test_owned_infers_the_same_scope_predicate_and_policy_parameter_as_explicit() -> None:
    from dryv.author.storage import Owner
    from dryv.compiler.modules.lowering.compile import compile_app

    def sessions(*, shorthand: bool, authorized: bool = True) -> Any:
        group = dryv.Group("identity")
        identifier = group.property("Id", dryv.Property.string())

        class Actor(dryv.Context):
            account = dryv.slot(identifier)

        signed_in = group.policy("SignedIn", provides=Actor)
        account = signed_in.field(Actor.account)

        @group.schema(role=dryv.SchemaRole.ENTITY)
        class Session(dryv.Schema):
            id = dryv.Field(identifier)
            account_id = dryv.Field(identifier)
            owner = Owner(account_id, account)
            facets = dryv.Storage("sessions", identity=(id,))

        count = group.property("Count", dryv.Property.integer())

        class Own(dryv.Parameters):
            account_id = dryv.Parameter(identifier)
            after = dryv.Parameter(identifier, optional=True)
            limit = dryv.Parameter(count, optional=True)

        @group.schema
        class Paging(dryv.Schema):
            after = dryv.Field(identifier).optional()
            limit = dryv.Field(count).optional()
            account_id = dryv.Field(identifier).optional()

        source = dryv.Read(Session)
        query = (
            source.owned()
            if shorthand
            else source.derive()
            .params(Own)
            .where(
                lambda row, args: (row.field(Session.account_id).equal(args.field(Own.account_id)),)
            )
        )
        assert not source.all_parameters()
        rows = group.read(
            "Rows", query.select(Session.id).order(lambda row: (row.field(Session.id).order(),))
        )

        @group.schema("Row", query=rows)
        class Row(dryv.Schema):
            pass

        @group.schema
        class Page(dryv.Schema):
            items = dryv.Field(Row).array()
            next = dryv.Field(identifier).optional()

        @group.operation
        class Sessions(Operation):
            input = Paging
            output = Page
            paging = dryv.Keyset(
                after=Paging.after,
                limit=Paging.limit,
                items=Page.items,
                next=Page.next,
                default=10,
                most=20,
            )
            role = dryv.OperationRole.LIST
            requires = (signed_in,) if authorized else ()
            reads = rows
            if not shorthand:
                scope = (Session.account_id, signed_in, Actor.account)
                binds = (Own.account_id, account)

        return compile_app(dryv.App("api").groups(group))

    assert sessions(shorthand=True) == sessions(shorthand=False)
    with pytest.raises(AuthoringError, match="guaranteed policy"):
        sessions(shorthand=True, authorized=False)


def test_owned_uses_the_concrete_schema_for_an_inherited_owner() -> None:
    from dryv.author.storage import Owner

    group = dryv.Group("identity")
    identifier = group.property("Id", dryv.Property.string())

    class Actor(dryv.Context):
        account = dryv.slot(identifier)

    signed_in = group.policy("SignedIn", provides=Actor)

    @group.schema(abstract=True)
    class PrivateRecord(dryv.Schema):
        account_id = dryv.Field(identifier)
        owner = Owner(account_id, signed_in.field(Actor.account))

    @group.schema(role=dryv.SchemaRole.ENTITY)
    class Session(PrivateRecord):
        id = dryv.Field(identifier)
        facets = dryv.Storage("sessions", identity=(id,))

    query = dryv.Read(Session).owned()
    assert query.owner_parameter is not None
    assert query.owner_parameter[0].name == "account_id"
    assert query.owner_parameter[1].slot is Actor.account
    group.read("Rows", query.most(25).select(Session.id))
    ir = compile_ir(dryv.App("api").groups(group).snapshot())
    assert ir.queries is not None
    rows = ir.queries["identity.Rows"]
    assert rows.root.ref == "#/schemas/identity.Session"
    assert rows.where[0].kind == "comparison"
    assert rows.where[0].column.field.ref == rows.root.ref
    assert rows.where[0].column.field.field == "account_id"

    @group.schema
    class Unrelated(dryv.Schema):
        account_id = dryv.Field(identifier)
        owner = Owner(PrivateRecord.account_id, signed_in.field(Actor.account))

    with pytest.raises(AuthoringError, match="owner field"):
        dryv.Read(Unrelated).owned()
