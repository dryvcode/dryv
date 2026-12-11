from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.modules.behavior.behavior import operation as native_operation
from dryv.author.modules.behavior.orchestration import operation_step as native_operation_step
from dryv.author.modules.behavior.orchestration import workflow as native_workflow
from dryv.author.modules.composition.composition import dryv as native_dryv
from dryv.author.modules.foundation.core import AuthoringError as native_AuthoringError
from dryv.author.modules.foundation.properties import prop as native_prop
from dryv.author.modules.schema.schemas import field as native_field
from dryv.author.modules.schema.schemas import schema as native_schema
from dryv.author.workflow import Call, Port, Ports, Workflow
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from tests.support.compilation import typescript_example


def test_typed_workflow_matches_official_and_snapshots_are_fresh(tmp_path: Path) -> None:
    group = dryv.Group("flow")
    message_text = group.property("Text", dryv.Property.string())

    @group.schema("Message")
    class Message(dryv.Schema):
        text = dryv.Field(message_text)

    operation = group.operation("Echo", dryv.Operation(input=Message, output=Message))

    class Request(Ports):
        message = Port(Message)

    class Response(Ports):
        message = Port(Message)

    flow = Workflow(inputs=Request, outputs=Response)
    echo = Call(operation).input(operation.input, flow.input(Request.message))
    flow.step("echo", echo).start(echo).output(Response.message, echo.output(operation.output))
    group.workflow("EchoFlow", flow)
    app = dryv.App("flow").groups(group).provides(operation)
    state = app.snapshot()
    actual = compile_ir(state)
    assert semantic_ir_digest(compile_ir(app.snapshot())) == semantic_ir_digest(actual)
    assert semantic_ir_digest(
        compile_ir(replace(state, declarations=tuple(reversed(state.declarations))))
    ) == semantic_ir_digest(actual)

    official = native_dryv.group("flow")
    values = official.properties({"Text": native_prop.string()})
    models = official.schemas({"Message": native_schema({"text": native_field(values.Text)})})
    operations = official.operations(
        {"Echo": native_operation().inputs(models.Message).outputs(models.Message)}
    )
    workflow = native_workflow().inputs(message=models.Message).outputs(message=models.Message)
    step = native_operation_step(operations.Echo).input(0, workflow.input(0))
    workflow.steps({"echo": step}).start("echo").bind_output(0, step.output(0))
    official.workflows({"EchoFlow": workflow})
    expected = compile_ir(
        native_dryv.app("flow").groups(official).provides(operations.Echo).snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "workflow")
    )


def test_failed_workflow_capture_does_not_poison_later_snapshots() -> None:
    group = dryv.Group("retryflow")
    endpoint = group.operation("Ping", dryv.Operation())
    local = Workflow()
    foreign = Workflow()
    step = Call(endpoint)
    foreign.step("foreign", step).start(step)
    local.start(step)
    group.workflow("Local", local)
    app = dryv.App("retryflow").groups(group).provides(endpoint)
    with pytest.raises(native_AuthoringError, match="local start"):
        app.snapshot()
    correct = Call(endpoint)
    local.step("correct", correct).start(correct)
    first = compile_ir(app.snapshot())
    assert semantic_ir_digest(first) == semantic_ir_digest(compile_ir(app.snapshot()))
    with pytest.raises(native_AuthoringError, match="reused"):
        Workflow().step("reuse", correct)


def test_cross_workflow_values_fail_even_with_identical_port_declarations() -> None:
    from capability_examples.approval import RequestPort, Reserve

    group = dryv.Group("foreignflow")
    first = Workflow(inputs=RequestPort)
    second = Workflow(inputs=RequestPort)
    call = Call(Reserve).input(Reserve.input, first.input(RequestPort.request))
    second.step("call", call).start(call)
    group.workflow("Second", second)
    with pytest.raises(native_AuthoringError, match="another workflow"):
        dryv.App("foreignflow").groups(group).snapshot()


def test_compensation_call_cannot_be_reused_as_another_step() -> None:
    from capability_examples.approval import Release, Reserve

    compensate = Call(Release)
    Call(Reserve).compensate(compensate)
    with pytest.raises(native_AuthoringError, match="dedicated"):
        Call(Reserve).compensate(compensate)
    with pytest.raises(native_AuthoringError, match="compensation"):
        Workflow().step("release", compensate)


def test_workflow_nested_field_paths_match_official_sdk() -> None:
    group = dryv.Group("paths")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Details")
    class Details(dryv.Schema):
        title = dryv.Field(text)

    @group.schema("Envelope")
    class Envelope(dryv.Schema):
        details = dryv.Field(Details)

    class Argument(dryv.Input):
        title = dryv.Field(text)

    class Input(Ports):
        envelope = Port(Envelope)

    class Output(Ports):
        title = Port(text)

    endpoint = group.operation("Echo", dryv.Operation(input=Argument, output=text))
    flow = Workflow(inputs=Input, outputs=Output)
    step = Call(endpoint).input(
        endpoint.input.field(Argument.title),
        flow.input(Input.envelope).field(Envelope.details).field(Details.title),
    )
    flow.step("echo", step).start(step).output(Output.title, step.output(endpoint.output))
    group.workflow("Echo", flow)
    actual = compile_ir(dryv.App("paths").groups(group).provides(endpoint).snapshot())
    official = native_dryv.group("paths")
    values = official.properties({"Text": native_prop.string()})
    details = official.schemas({"Details": native_schema({"title": native_field(values.Text)})})
    envelope = official.schemas(
        {"Envelope": native_schema({"details": native_field(details.Details)})}
    )
    operations = official.operations(
        {"Echo": native_operation().inputs(title=values.Text).outputs(values.Text)}
    )
    workflow = native_workflow().inputs(envelope=envelope.Envelope).outputs(title=values.Text)
    call = native_operation_step(operations.Echo).input(0, workflow.input(0).at("details", "title"))
    workflow.steps({"echo": call}).start("echo").bind_output(0, call.output(0))
    official.workflows({"Echo": workflow})
    expected = compile_ir(
        native_dryv.app("paths").groups(official).provides(operations.Echo).snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
