"""An abstract operation reaches the Runtime IR as a parent; the child extends it."""

from dryv.author import dryv
from dryv.author.operation import Operation
from dryv.author.policy import Policy
from dryv.compiler.modules.lowering import compile_ir


def test_abstract_operation_compiles_to_an_ir_parent() -> None:
    group = dryv.Group("bases")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Item")
    class Item(dryv.Schema):
        name = dryv.Field(text)

    @group.policy
    class Member(Policy):
        custom = True

    @group.operation
    class Reading(Operation, abstract=True):
        policies = (Member,)
        tags = ("audited",)

    @group.operation
    class ReadItem(Reading):
        input = Item
        output = Item
        tags = ("mine",)

    ir = compile_ir(dryv.App("bases").groups(group).snapshot())
    parent = ir.operations["bases.Reading"]
    child = ir.operations["bases.ReadItem"]
    assert parent.abstract is True and parent.access.policies
    assert child.abstract is False
    assert child.extends is not None and child.extends.ref == "#/operations/bases.Reading"
    assert child.tags == ["mine"] and not child.access.policies


def test_group_and_feature_bases_compile_to_ir_parents() -> None:
    base = dryv.Group("base", abstract=True)
    base.tags("shared")
    docs = dryv.Group("docs", extends=base)
    mark = docs.feature("Mark", abstract=True)
    docs.feature("Save", extends=mark)

    ir = compile_ir(dryv.App("bases2").groups(base, docs).snapshot())
    assert ir.groups["base"].abstract is True
    assert ir.groups["docs"].extends is not None
    assert ir.features["docs.Mark"].abstract is True
    assert ir.features["docs.Save"].extends is not None
