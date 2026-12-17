"""An abstract operation base is declared once and extended from any group; the closest authenticated wins."""

from dryv.author import dryv
from dryv.author.operation import Operation
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def test_a_base_in_one_group_is_the_parent_of_an_operation_in_another() -> None:
    common = dryv.Group("common")
    other = dryv.Group("other")
    first = dryv.Group("first")
    Id = common.property("Id", dryv.Property.string())

    @common.schema("Key")
    class Key(dryv.Schema):
        id = dryv.Field(Id)

    @common.operation
    class Signed(Operation, abstract=True):
        authenticated = True

    @other.operation
    class Open(Signed):
        input = Key
        authenticated = False

    @first.operation
    class Kept(Signed):
        input = Key

    ir = compile_ir(dryv.App("shared").groups(common, other, first).snapshot())
    assert ir.operations["other.Open"].extends is not None
    assert ir.operations["other.Open"].access.authenticated is False
    assert ir.operations["first.Kept"].access.authenticated is True
    assert not [item for item in validate_runtime_ir(ir).diagnostics if item.severity == "error"]
