"""The closest choice about undeclared input properties reaches the operation."""

from dryv.author import dryv
from dryv.compiler.modules.lowering import compile_ir


def test_an_operation_choice_replaces_the_group_choice() -> None:
    group = dryv.Group("orders").unknown_properties("reject")
    identifier = group.property("Id", dryv.Property.string.uuid())

    class Input(dryv.Input):
        reference = dryv.Field(identifier)

    group.operation("Submit", dryv.Operation(input=Input))
    group.operation("Hook", dryv.Operation(input=Input).unknown_properties("keep"))

    ir = compile_ir(dryv.App("orders").groups(group).snapshot())

    chosen = {
        name: item.input.unknown_properties for name, item in ir.operations.items() if item.input
    }
    assert chosen == {"orders.Submit": "reject", "orders.Hook": "keep"}
