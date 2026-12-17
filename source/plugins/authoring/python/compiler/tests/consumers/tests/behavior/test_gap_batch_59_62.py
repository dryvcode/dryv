"""Class-style properties type parameters, handwritten lists page, reads select arrays."""

from typing import ClassVar

from dryv.author import dryv
from dryv.author.operation import Operation
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def _errors(ir: object) -> list[str]:
    return [
        item.code
        for item in validate_runtime_ir(ir).diagnostics  # type: ignore[arg-type]
        if item.severity == "error"
    ]


def test_a_class_style_property_types_a_read_parameter_and_an_array_is_selected() -> None:
    group = dryv.Group("tokens")

    @group.property("Cursor")
    class Cursor(dryv.Property[str]):
        base = dryv.Property.string()

    Scope = group.property("Scope", dryv.Property.string())

    @group.schema("Token", role=dryv.SchemaRole.ENTITY)
    class Token(dryv.Schema):
        id = dryv.Field(Scope)
        scopes = dryv.Field(Scope).array()

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("tokens").identity(cls.id))

    class Search(dryv.Parameters):
        after = dryv.Parameter(Cursor, optional=True)

    group.read("List", dryv.Read(Token).params(Search).select(Token.id, Token.scopes).most(50))
    ir = compile_ir(dryv.App("tokens").groups(group).snapshot())
    query = ir.queries["tokens.List"]
    assert "after" in query.parameters
    assert _errors(ir) == []


def test_a_handwritten_list_declares_its_paging_without_a_read() -> None:
    group = dryv.Group("lists")
    Text = group.property("Text", dryv.Property.string())
    Count = group.property("Count", dryv.Property.integer())

    @group.schema("Row")
    class Row(dryv.Schema):
        id = dryv.Field(Text)

    class Ask(dryv.Schema):
        cursor = dryv.Field(Text).optional()
        limit = dryv.Field(Count).optional()

    @group.schema("Page")
    class Page(dryv.Schema):
        rows = dryv.Field(Row).array()
        next_cursor = dryv.Field(Text).optional()

    group.schema("Ask")(Ask)

    @group.operation
    class ListThings(Operation):
        input = Ask
        output = Page
        custom = ("external",)
        paging: ClassVar[dryv.Keyset] = dryv.Keyset(
            after=Ask.cursor,
            limit=Ask.limit,
            items=Page.rows,
            next=Page.next_cursor,
            default=20,
            most=100,
        )

    ir = compile_ir(dryv.App("lists").groups(group).snapshot())
    paging = ir.operations["lists.ListThings"].paging
    assert paging is not None
    assert paging.kind == "keyset" and paging.max_limit == 100
    assert paging.inputs == {"after": "cursor", "limit": "limit"}
    assert paging.outputs == {"items": "rows", "next": "next_cursor"}
    assert _errors(ir) == []


def test_an_owner_value_is_typed_on_the_slot() -> None:
    group = dryv.Group("owned")
    Id = group.property("Id", dryv.Property.string())

    class Actor(dryv.Context):
        account = dryv.slot(Id)

    SignedIn = group.policy("SignedIn", provides=Actor)

    class Doc(dryv.Schema):
        owner_id = dryv.Field(Id)

    value = dryv.Owner(Doc.owner_id, SignedIn.field(Actor.account))
    assert value.value is not None


def test_paging_that_names_an_item_field_that_is_not_an_array_is_refused() -> None:
    import pytest
    from dryv.compiler.modules.resolution.index import AuthoringValidationError

    group = dryv.Group("badpage")
    Text = group.property("Text", dryv.Property.string())

    class Ask(dryv.Schema):
        cursor = dryv.Field(Text).optional()
        limit = dryv.Field(Text).optional()

    @group.schema("Page")
    class Page(dryv.Schema):
        rows = dryv.Field(Text)
        next_cursor = dryv.Field(Text).optional()

    group.schema("Ask")(Ask)

    @group.operation
    class ListThings(Operation):
        input = Ask
        output = Page
        custom = ("external",)
        paging: ClassVar[dryv.Keyset] = dryv.Keyset(
            after=Ask.cursor,
            limit=Ask.limit,  # type: ignore[arg-type]
            items=Page.rows,  # type: ignore[arg-type]
            next=Page.next_cursor,
            most=100,
        )

    with pytest.raises(AuthoringValidationError, match="array"):
        compile_ir(dryv.App("badpage").groups(group).snapshot())
