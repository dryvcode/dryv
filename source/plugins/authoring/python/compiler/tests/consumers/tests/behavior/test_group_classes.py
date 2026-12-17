"""A group written as a class: `class Docs(Domain)` is the group `docs`."""

from typing import Any, cast

from dryv.author import Group, dryv
from dryv.author.operation import Operation
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def test_a_group_class_registers_what_it_is_given() -> None:
    class Domain(Group, abstract=True):
        tags = ("internal",)  # type: ignore[assignment]

    class Docs(Domain):
        """Everything about documents."""

        tags = ("docs",)

    # A type checker sees the methods of `Group` unbound, so the class is typed as `Any` here.
    docs: Any = Docs
    Text = docs.property("Text", dryv.Property.string())

    @docs.schema("Chunk")
    class Chunk(dryv.Schema):
        line = dryv.Field(Text)

    @docs.operation
    class Tail(Operation):
        output = Chunk

    ir = compile_ir(dryv.App("docs_app").groups(Domain, Docs).snapshot())
    group = ir.groups["docs"]
    assert group.description == "Everything about documents."
    assert group.tags == ["docs"]
    assert "docs.Tail" in ir.operations
    assert [item.code for item in validate_runtime_ir(ir).diagnostics] == []


def test_a_camel_case_class_name_becomes_a_kebab_case_group() -> None:
    class BillingEngine(Group):
        pass

    assert cast("Any", BillingEngine).raw.group_name() == "billing-engine"
