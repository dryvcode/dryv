"""Typed transaction literals and nested object bindings, with no record execution."""

from enum import Enum

from dryv.author import dryv
from dryv.author.access import StoreAccess

domain = dryv.Group("construction")
Text = domain.property("Text", dryv.Property.string())
Count = domain.property("Count", dryv.Property.integer())
Flag = domain.property("Flag", dryv.Property.boolean())
Pair = domain.property("Pair", dryv.Property.tuple(Text, Count))
Scores = domain.property("Scores", dryv.Property.record(Text, Count))


class State(Enum):
    OPEN = "open"
    CLOSED = "closed"


StateValue = domain.property("State", dryv.Property.enum(State))


class Profile(dryv.Composite):
    city = dryv.Field(Text)
    active = dryv.Field(Flag)


ProfileValue = domain.property("Profile", dryv.Property.composite(Profile))


@domain.schema("Request")
class Request(dryv.Schema):
    label = dryv.Field(Text)


@domain.schema("Result")
class Result(dryv.Schema):
    note = dryv.Field(Text).nullable()
    profile = dryv.Field(ProfileValue)
    tags = dryv.Field(Text).array(min=1, max=3)
    pair = dryv.Field(Pair)
    scores = dryv.Field(Scores)
    state = dryv.Field(StateValue)


Echo = domain.operation(
    "Echo",
    dryv.Operation(input=Result, output=Result).effects(
        reads=True,
        transaction=dryv.Participation.PARTICIPANT,
    ),
)


def assemble(tx: dryv.Transaction[Request]) -> dryv.Result[Result]:
    profile = tx.object(
        Profile,
        dryv.bind(Profile.city, tx.input.field(Request.label)),
        dryv.bind(Profile.active, tx.literal(True)),
    )
    payload = tx.object(
        Result,
        dryv.bind(Result.note, tx.literal(None)),
        dryv.bind(Result.profile, profile),
        dryv.bind(Result.tags, tx.literal(["authored", "typed"])),
        dryv.bind(Result.pair, tx.literal(("first", 1))),
        dryv.bind(Result.scores, tx.literal({"first": 1})),
        dryv.bind(Result.state, tx.literal(State.OPEN)),
    )
    echoed = tx.call("echo", Echo, payload)
    return dryv.result(Result, echoed)


Build = domain.transaction("Build", input=Request, output=Result, steps=assemble)


class Database(dryv.Stores):
    main = dryv.Store("main")


app = (
    dryv.App("construction")
    .groups(domain)
    .stores(Database)
    .provides(Echo)
    .access(StoreAccess(read=True))
)
