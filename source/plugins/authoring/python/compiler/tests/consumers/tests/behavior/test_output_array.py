"""`output = (Item,)` on a class operation returns a list of the item."""

import pytest
from dryv.author import dryv
from dryv.author.contracts.diagnostics import AuthoringError
from dryv.author.operation import Operation
from dryv.compiler.modules.lowering import compile_ir


def test_a_list_of_one_schema_is_an_array_output() -> None:
    group = dryv.Group("array_output")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Item")
    class Item(dryv.Schema):
        name = dryv.Field(text)

    @group.operation
    class ListItems(Operation):
        output = (Item,)

    ir = compile_ir(dryv.App("array_output").groups(group).snapshot())
    output = ir.operations["array_output.ListItems"].output
    assert output is not None and output.array is not None

    with pytest.raises(AuthoringError, match="names one item type"):

        @group.operation
        class Two(Operation):
            output = (Item, Item)
