"""Nested workflow steps use the same explicit compensation contract as calls."""

import sys
from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.workflow import Call, Nested, Port, Ports, Workflow
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def test_nested_workflow_compensation_validates_with_engine() -> None:
    domain = dryv.Group("nestedcompensation")
    Text = domain.property("Text", dryv.Property.string())

    @domain.schema("Payload")
    class Payload(dryv.Schema):
        text = dryv.Field(Text)

    class PayloadPort(Ports):
        payload = Port(Payload)

    echo = domain.operation("Echo", dryv.Operation(input=Payload, output=Payload))
    undo = domain.operation("Undo", dryv.Operation(input=Payload))
    child = Workflow(inputs=PayloadPort, outputs=PayloadPort)
    call = Call(echo).input(echo.input, child.input(PayloadPort.payload))
    child.step("echo", call).start(call).output(PayloadPort.payload, call.output(echo.output))
    domain.workflow("Child", child)
    parent = Workflow(inputs=PayloadPort, outputs=PayloadPort)
    nested = Nested(child).input(PayloadPort.payload, parent.input(PayloadPort.payload))
    nested.compensate(Call(undo).input(undo.input, nested.output(PayloadPort.payload)))
    parent.step("child", nested).start(nested).output(
        PayloadPort.payload, nested.output(PayloadPort.payload)
    )
    domain.workflow("Parent", parent)
    assert validate_runtime_ir(
        compile_ir(dryv.App("nestedcompensation").groups(domain).provides(echo, undo).snapshot())
    ).valid


def test_nested_compensation_has_independent_typescript_and_subprocess_evidence(
    tmp_path: Path,
) -> None:
    from dryv.compiler.modules.execution.project import capture_author_entrypoint

    from capability_examples.nestedcompensation import app
    from tests.support.compilation import typescript_example

    actual = compile_ir(app.snapshot())
    assert validate_runtime_ir(actual).valid
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(app.snapshot()))
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "nestedcompensation")
    )
    entry = Path(__file__).resolve().parents[2] / "nestedcompensation_author.py"
    captured = capture_author_entrypoint(str(entry), python_executable=sys.executable)
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(captured.state))


def test_nested_compensation_checks_dedicated_call_and_failed_capture_recovery() -> None:
    group = dryv.Group("compensationownership")
    Text = group.property("Text", dryv.Property.string())

    @group.schema("Payload")
    class Payload(dryv.Schema):
        text = dryv.Field(Text)

    class Input(Ports):
        value = Port(Payload)

    child = Workflow()
    ping = group.operation("Ping", dryv.Operation())
    undo = group.operation("Undo", dryv.Operation(input=Payload))
    start = Call(ping)
    child.step("ping", start).start(start)
    group.workflow("Child", child)
    parent = Workflow(inputs=Input)
    nested = Nested(child)
    compensation = Call(undo)
    nested.compensate(compensation)
    parent.step("child", nested).start(nested)
    group.workflow("Parent", parent)
    app = dryv.App("compensationownership").groups(group).provides(ping, undo)
    with pytest.raises(dryv.AuthoringError, match="every input port"):
        app.snapshot()
    compensation.input(undo.input, parent.input(Input.value))
    assert validate_runtime_ir(compile_ir(app.snapshot())).valid
    with pytest.raises(dryv.AuthoringError, match="dedicated"):
        Nested(child).compensate(compensation)
    with pytest.raises(dryv.AuthoringError, match="cannot be attached"):
        parent.step("undo", compensation)
    with pytest.raises(dryv.AuthoringError, match="already configured"):
        nested.compensate(Call(undo))


def test_nested_compensation_rejects_foreign_workflow_values() -> None:
    from capability_examples.nestedcompensation import PayloadPort, child, undo

    local = dryv.Group("foreigncompensation")
    parent = Workflow(inputs=PayloadPort)
    foreign = Workflow(inputs=PayloadPort)
    nested = Nested(child).input(PayloadPort.payload, parent.input(PayloadPort.payload))
    nested.compensate(Call(undo).input(undo.input, foreign.input(PayloadPort.payload)))
    parent.step("child", nested).start(nested)
    local.workflow("Parent", parent)
    with pytest.raises(dryv.AuthoringError, match="another workflow"):
        dryv.App("foreigncompensation").groups(local).snapshot()
