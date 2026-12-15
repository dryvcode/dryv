"""Sequential declarations produce explicit, independently reproducible workflow graphs."""

from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.workflow import Call, Flow, Port, Ports, Workflow, days
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from tests.support.compilation import typescript_example


def test_sequential_workflow_matches_explicit_typescript_graph(tmp_path: Path) -> None:
    group = dryv.Group("publication")
    digest_property = group.property("Digest", dryv.Property.string())

    @group.schema("Review")
    class Review(dryv.Schema):
        digest = dryv.Field(digest_property)

    class ReleaseInput(Ports):
        digest = Port(digest_property)

    reserve = group.operation("Reserve", dryv.Operation())
    release = group.operation("Release", dryv.Operation())
    publish = group.operation("Publish", dryv.Operation(input=Review))
    approved = group.event("Approved", dryv.Event(payload=Review).delivery(dryv.GUARANTEED))

    @group.workflow
    class Publication(Workflow):
        inputs = ReleaseInput

        def steps(self, flow: Flow) -> None:
            flow.call(reserve, undo=release)
            approval = flow.wait(approved, most=days(3)).match(
                Review.digest, flow.input(ReleaseInput.digest)
            )
            flow.call(publish).input(publish.input, approval.payload())

    app = dryv.App("publication").groups(group).provides(reserve, release, publish)
    ir = compile_ir(app.snapshot())
    assert validate_runtime_ir(ir).valid
    assert semantic_ir_digest(ir) == semantic_ir_digest(compile_ir(app.snapshot()))
    assert semantic_ir_digest(ir) == semantic_ir_digest(
        typescript_example(tmp_path, "workflowsteps")
    )


def test_explicit_bound_undo_and_repeated_operation_names() -> None:
    group = dryv.Group("queue")
    value = group.property("Text", dryv.Property.string())

    @group.schema("Ticket")
    class Ticket(dryv.Schema):
        id = dryv.Field(value)

    class Request(Ports):
        ticket = Port(Ticket)

    reserve = group.operation("Reserve", dryv.Operation(input=Ticket, output=Ticket))
    release = group.operation("Release", dryv.Operation(input=Ticket))

    @group.workflow
    class Reservations(Workflow):
        inputs = Request
        outputs = Request

        def steps(self, flow: Flow) -> None:
            ticket = flow.input(Request.ticket)
            flow.call(reserve, undo=Call(release).input(release.input, ticket)).input(
                reserve.input, ticket
            )
            last = flow.call(reserve, name="Again").input(reserve.input, ticket)
            flow.output(Request.ticket, last.output(reserve.output))

    app = dryv.App("queue").groups(group).provides(reserve, release)
    ir = compile_ir(app.snapshot())
    assert validate_runtime_ir(ir).valid
    graph = ir.workflows["queue.Reservations"]
    first = graph.steps["Reserve"]
    assert first.kind == "operation" and first.compensation
    assert first.compensation.inputs[0].source.kind == "workflow-input"
    assert graph.transitions[0].to.step == "Again"


def test_missing_correlation_and_reused_names_fail_before_registration() -> None:
    group = dryv.Group("pending")
    event = group.event("Ready", dryv.Event().delivery(dryv.GUARANTEED))
    reserve = group.operation("Reserve", dryv.Operation())

    class Unmatched(Workflow):
        def steps(self, flow: Flow) -> None:
            flow.wait(event, most=days(1))

    class Repeated(Workflow):
        def steps(self, flow: Flow) -> None:
            flow.call(reserve)
            flow.call(reserve)

    with pytest.raises(AuthoringError, match="explicit match"):
        group.workflow(Unmatched)
    with pytest.raises(AuthoringError, match="duplicate"):
        group.workflow(Repeated)
    with pytest.raises(AuthoringError, match="positive"):
        days(0)
