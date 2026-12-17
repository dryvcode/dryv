"""`cost = CHEAP` or `COSTLY` reaches the Runtime IR as a role word and the closest one wins."""

import pytest
from dryv.author import dryv
from dryv.author.operation import Operation
from dryv.author.roles import CHEAP, COSTLY
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.operation_bases import resolve_operation_bases


def test_cost_is_a_role_and_a_child_replaces_the_base_cost() -> None:
    group = dryv.Group("cost")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Item")
    class Item(dryv.Schema):
        name = dryv.Field(text)

    @group.operation
    class Heavy(Operation, abstract=True):
        cost = COSTLY

    @group.operation
    class Light(Heavy):
        input = Item
        output = Item
        cost = CHEAP

    @group.operation
    class Plain(Heavy):
        input = Item
        output = Item

    ir = compile_ir(dryv.App("cost").groups(group).snapshot())
    assert ir.operations["cost.Light"].roles == ["cheap"]
    effective = resolve_operation_bases(ir)
    assert effective.operations["cost.Light"].roles == ["cheap"]
    assert effective.operations["cost.Plain"].roles == ["costly"]


def test_an_operation_is_cheap_or_costly_not_both() -> None:
    group = dryv.Group("cost_both")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Item")
    class Item(dryv.Schema):
        name = dryv.Field(text)

    built = dryv.Operation(input=Item, output=Item)
    built.cost(CHEAP)
    built.cost(COSTLY)
    group.operation("Both", built)
    ir = compile_ir(dryv.App("cost_both").groups(group).snapshot())
    assert ir.operations["cost_both.Both"].roles == ["costly"]
    with pytest.raises(Exception, match="cost is"):
        built.cost("free")  # type: ignore[arg-type]


def test_a_read_carries_cost_tags_and_notes_into_the_ir() -> None:
    group = dryv.Group("cost_read")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Item", role=dryv.SchemaRole.ENTITY)
    class Item(dryv.Schema):
        name = dryv.Field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("items"))

    @dryv.shape(source=Item)
    class ItemRow(dryv.Shape):
        name = dryv.column(Item.name)

    group.read("Items", dryv.Read(Item).most(100).select(ItemRow).cost(COSTLY).tags("export"))
    ir = compile_ir(dryv.App("cost_read").groups(group).snapshot())
    query = next(iter(ir.queries.values()))
    assert query.roles == ["costly"] and query.tags == ["export"]
