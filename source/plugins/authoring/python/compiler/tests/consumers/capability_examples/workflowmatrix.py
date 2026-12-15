"""Event/listener and workflow contracts with typed paths and explicit control policies."""

from typing import Literal

from dryv.author import dryv
from dryv.author.workflow import Call, Port, Ports, Wait, Workflow

domain = dryv.Group("workflowmatrix")
Text = domain.property("Text", dryv.Property.string())


@domain.schema("Details")
class Details(dryv.Schema):
    key = dryv.Field(Text)


@domain.schema("Message")
class Message(dryv.Schema):
    details = dryv.Field(Details)


class Inputs(Ports):
    request = Port(Message)


class Outputs(Ports):
    response = Port(Message)


class TextInput(dryv.Input):
    text = dryv.Field(Text)


Echo = domain.operation("Echo", dryv.Operation(input=Message, output=Message))
ConsumeText = domain.operation("ConsumeText", dryv.Operation(input=TextInput))
Noop = domain.operation("Noop", dryv.Operation())
Allowed = domain.expression("Allowed", dryv.expression.value(True))
MayAdvance = domain.policy("MayAdvance", rule=Allowed)
Changed = domain.event(
    "Changed",
    dryv.Event(payload=Message)
    .delivery(dryv.GUARANTEED)
    .role("domain")
    .description("An authored domain event")
    .tags("domain")
    .explain(dryv.Explanation.Kind.INFO, "Listeners require downstream implementations"),
)
TextChanged = domain.event(
    "TextChanged", dryv.Event(payload=Text).delivery(dryv.GUARANTEED).role("integration")
)
ConsumeText.on(TextChanged)
Pulse = domain.event("Pulse", dryv.Event().delivery(dryv.GUARANTEED).role("notification"))
Noop.on(Pulse)

Await = (
    Workflow(inputs=Inputs, outputs=Outputs)
    .role("approval")
    .description("An explicitly correlated event wait")
    .tags("approval")
    .explain(dryv.Explanation.Kind.INFO, "A contract rather than a running process")
)
echo = Call(Echo).input(Echo.input, Await.input(Inputs.request))
wait = Wait(Changed, timeout=60)
# Explicit event-side prefix, followed by an invariant typed field handle.
wait.match(
    Details.key,
    Await.input(Inputs.request).field(Message.details).field(Details.key),
    within=wait.payload().field(Message.details),
)
Await.step("echo", echo).step("changed", wait).start(echo).transition(echo, wait, when=MayAdvance)
Await.output(Outputs.response, wait.payload())
Await.on_failure("park").on_cancel("cancel").on_race_loss("retain")
domain.workflow("Await", Await)
Echo.on(Changed)
Await.on(Changed)

# Absent inputs/outputs need no manufactured ports or values.
Empty = Workflow()
noop = Call(Noop)
Empty.step("noop", noop).start(noop)
domain.workflow("Empty", Empty)


class ScalarInput(Ports):
    text = Port(Text)


class ScalarOutput(Ports):
    text = Port(Text)


PassScalar = Workflow(inputs=ScalarInput, outputs=ScalarOutput)
consume = Call(ConsumeText).input(
    ConsumeText.input.field(TextInput.text), PassScalar.input(ScalarInput.text)
)
PassScalar.step("consume", consume).start(consume).output(
    ScalarOutput.text, PassScalar.input(ScalarInput.text)
)
domain.workflow("PassScalar", PassScalar)

roles: tuple[tuple[str, Literal["saga", "process", "scheduled"]], ...] = (
    ("Saga", "saga"),
    ("Process", "process"),
    ("Scheduled", "scheduled"),
)
for name, role in roles:
    # Separate declarations keep authored names explicit and preserve the fixed role vocabulary.
    flow = Workflow().role(role)
    step = Call(Noop)
    flow.step("noop", step).start(step)
    domain.workflow(name, flow)

app = dryv.App("workflowmatrix").groups(domain).provides(Echo, ConsumeText, Noop)
