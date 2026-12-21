"""Explicit all-join aggregation and first-success result selection."""

from dryv.author import dryv
from dryv.author.access import StoreAccess

domain = dryv.Group("joins")
Text = domain.property("Text", dryv.Property.string())


@domain.schema("Message")
class Message(dryv.Schema):
    text = dryv.Field(Text)


class Input(dryv.Ports):
    message = dryv.Port(Message)


class Winner(dryv.Ports):
    message = dryv.Port(Message)


class Pair(dryv.Ports):
    left = dryv.Port(Message)
    right = dryv.Port(Message)


Echo = domain.operation("Echo", dryv.Operation(input=Message, output=Message))
Undo = domain.operation("Undo", dryv.Operation(input=Message))

# All joins aggregate separately declared output ports, not an implicit array.
Together = dryv.Workflow(inputs=Input, outputs=Pair)
both = dryv.Join(mode="all", outputs=Pair)
split = dryv.Fork(both)
left = dryv.Call(Echo).input(Echo.input, Together.input(Input.message))
right = dryv.Call(Echo).input(Echo.input, Together.input(Input.message))
both.bind(left, Pair.left, left.output(Echo.output))
both.bind(right, Pair.right, right.output(Echo.output))
Together.step("fork", split).step("left", left).step("right", right).step("join", both)
Together.start(split).transition(split, left).transition(split, right)
Together.transition(left, both).transition(right, both)
Together.output(Pair.left, both.output(Pair.left)).output(Pair.right, both.output(Pair.right))
domain.workflow("Together", Together)

# Each branch binds every first-success output. Race-loss handling remains explicit.
Race = dryv.Workflow(inputs=Input, outputs=Winner)
winner = dryv.Join(mode="first-success", outputs=Winner)
race = dryv.Fork(winner)
fast = dryv.Call(Echo).input(Echo.input, Race.input(Input.message))
slow = dryv.Call(Echo).input(Echo.input, Race.input(Input.message))
fast.compensate(dryv.Call(Undo).input(Undo.input, Race.input(Input.message)))
slow.compensate(dryv.Call(Undo).input(Undo.input, Race.input(Input.message)))
winner.bind(fast, Winner.message, fast.output(Echo.output))
winner.bind(slow, Winner.message, slow.output(Echo.output))
Race.step("fork", race).step("fast", fast).step("slow", slow).step("join", winner)
Race.start(race).transition(race, fast).transition(race, slow)
Race.transition(fast, winner).transition(slow, winner)
Race.output(Winner.message, winner.output(Winner.message))
Race.on_failure("park").on_cancel("compensate").on_race_loss("compensate")
domain.workflow("Race", Race)


class Database(dryv.Stores):
    control = dryv.Store("control", execution_namespace="joins_execution")


app = (
    dryv.App("joins")
    .groups(domain)
    .stores(Database)
    .provides(Echo, Undo)
    .access(StoreAccess(read=True, write=True))
    .execution(None, Together, Race)
)
