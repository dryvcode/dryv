"""`output = Stream(Chunk)` makes an operation's output a sequence that arrives over time."""

from dryv.author import Stream, dryv
from dryv.author.operation import Operation
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def test_a_streamed_output_is_marked_in_the_contract() -> None:
    group = dryv.Group("tail")
    Text = group.property("Text", dryv.Property.string())

    @group.schema("Chunk")
    class Chunk(dryv.Schema):
        line = dryv.Field(Text)

    @group.operation
    class TailLogs(Operation):
        output = Stream(Chunk)

    ir = compile_ir(dryv.App("tail").groups(group).snapshot())
    operation = ir.operations["tail.TailLogs"]
    assert operation.output is not None
    assert operation.output.stream is True
    assert [item.code for item in validate_runtime_ir(ir).diagnostics] == []


def test_a_streamed_input_is_one_named_field_beside_the_others() -> None:
    group = dryv.Group("term")
    Text = group.property("Text", dryv.Property.string())

    @group.schema("CheckoutId")
    class CheckoutId(dryv.Schema):
        id = dryv.Field(Text)

    @group.schema("Keys")
    class Keys(dryv.Schema):
        key = dryv.Field(Text)

    @group.schema("Chunk")
    class Chunk(dryv.Schema):
        data = dryv.Field(Text)

    @group.operation
    class Run(Operation):
        input = (CheckoutId, Stream(Keys))
        output = Stream(Chunk)

    ir = compile_ir(dryv.App("term").groups(group).snapshot())
    operation = ir.operations["term.Run"]
    assert operation.input is not None and operation.input.fields is not None
    streams = {port.name: port.stream for port in operation.input.fields}
    assert streams == {"id": None, "keys": True}
    assert [item.code for item in validate_runtime_ir(ir).diagnostics] == []
