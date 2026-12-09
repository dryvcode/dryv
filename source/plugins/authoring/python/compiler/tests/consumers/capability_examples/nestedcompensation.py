"""Explicit undo operation for a successfully completed nested workflow step."""

from dryv.author import dryv
from dryv.author.workflow import Call, Nested, Port, Ports, Workflow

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

# Compensation is a contract; handlers and durable workflow execution are supplied separately.
app = dryv.App("nestedcompensation").groups(domain).provides(echo, undo)
