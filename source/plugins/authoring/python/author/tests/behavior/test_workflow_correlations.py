"""Nested correlations use typed event payload paths and keep wait ownership."""

import pytest

from dryv.author import dryv
from dryv.author.contracts import WorkflowState
from dryv.author.contracts.behavior.workflow import WaitStepState


def test_nested_event_correlation_uses_the_existing_canonical_path() -> None:
    domain = dryv.Group("correlation")
    text = domain.property("Text", dryv.Property.string())

    @domain.schema("Details")
    class Details(dryv.Schema):
        key = dryv.Field(text)

    @domain.schema("Message")
    class Message(dryv.Schema):
        details = dryv.Field(Details)

    class Inputs(dryv.Ports):
        key = dryv.Port(text)

    changed = domain.event("Changed", dryv.Event(payload=Message).delivery(dryv.GUARANTEED))
    flow = dryv.Workflow(inputs=Inputs)
    wait = dryv.Wait(changed)
    wait.match(Details.key, flow.input(Inputs.key), within=wait.payload().field(Message.details))
    flow.step("wait", wait).start(wait)
    domain.workflow("Await", flow)
    app = dryv.App("correlation").groups(domain)
    state = next(
        item.state for item in app.snapshot().declarations if isinstance(item.state, WorkflowState)
    )
    step = state.steps["wait"]
    assert isinstance(step, WaitStepState)
    assert step.correlation is not None
    assert step.correlation[0].event_path == ("details", "key")
    assert app.snapshot() == app.snapshot()
    foreign = dryv.Wait(changed)
    # A typed object of the right shape still has to belong to the receiving wait.
    wait.match(Details.key, flow.input(Inputs.key), within=foreign.payload().field(Message.details))
    flow.step("foreign", foreign)
    with pytest.raises(dryv.AuthoringError, match="receiving wait"):
        app.snapshot()
