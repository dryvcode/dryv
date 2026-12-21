"""Explicit transaction guards, evaluation, branches and recoverable savepoints."""

from dryv.author import dryv
from dryv.author.access import StoreAccess

domain = dryv.Group("controlflow")
Count = domain.property("Count", dryv.Property.integer())


@domain.schema("Request")
class Request(dryv.Schema):
    amount = dryv.Field(Count)


@domain.schema("Response")
class Response(dryv.Schema):
    total = dryv.Field(Count)


class Check(dryv.Context):
    amount = dryv.slot(Count)


Positive = domain.expression(
    "Positive",
    contexts=Check,
    build=lambda context: dryv.expression.greater_than(
        context.field(Check.amount), dryv.expression.value(0)
    ),
)
Increment = domain.computation(
    "Increment",
    contexts=Check,
    output=Count,
    build=lambda context: dryv.expression.add(
        context.field(Check.amount), dryv.expression.value(1)
    ),
)
Denied = domain.failure("Denied", "DENIED")
Signal = domain.operation(
    "Signal",
    dryv.Operation()
    .effects(reads=True, transaction=dryv.Participation.PARTICIPANT)
    .failures(Denied),
)


def run(tx: dryv.Transaction[Request]) -> dryv.Result[Response]:
    amount = dryv.bind(Check.amount, tx.input.field(Request.amount))
    tx.require(Positive, Denied, amount)

    def accepted(branch: dryv.Transaction[Request]) -> None:
        branch.savepoint(
            "recoverable",
            lambda nested: nested.call("accepted", Signal),
            recover=(Denied,),
        )

    tx.branch(
        "choose",
        Positive,
        amount,
        yes=accepted,
        no=lambda branch: branch.call("declined", Signal),
    )
    total = tx.evaluate("increment", Increment, amount)
    return dryv.result(Response, dryv.bind(Response.total, total))


Plan = domain.transaction("Plan", input=Request, output=Response, steps=run)


class Database(dryv.Stores):
    main = dryv.Store("main")


app = (
    dryv.App("controlflow")
    .groups(domain)
    .stores(Database)
    .provides(Signal)
    .access(StoreAccess(read=True))
)
