"""Typed element paths are guaranteed by declared field cardinality."""

from dryv.author import dryv
from dryv.author.access import StoreAccess

domain = dryv.Group("arraypaths")
Text = domain.property("Text", dryv.Property.string())


@domain.schema("Item")
class Item(dryv.Schema):
    title = dryv.Field(Text)


@domain.schema("Request")
class Request(dryv.Schema):
    items = dryv.Field(Item).array(min=2)
    titles = dryv.Field(Text).array(min=1)


@domain.schema("Response")
class Response(dryv.Schema):
    title = dryv.Field(Text)


class Check(dryv.Context):
    title = dryv.slot(Text)


TitleOf = domain.computation(
    "TitleOf",
    contexts=Check,
    output=Text,
    build=lambda context: context.field(Check.title),
)


def second(tx: dryv.Transaction[Request]) -> dryv.Result[Response]:
    title = tx.input.field(Request.items).item(1).field(Item.title)
    evaluated = tx.evaluate("title", TitleOf, dryv.bind(Check.title, title))
    return dryv.result(Response, dryv.bind(Response.title, evaluated))


Second = domain.transaction("Second", input=Request, output=Response, steps=second)


class Inputs(dryv.Ports):
    request = dryv.Port(Request)


class Outputs(dryv.Ports):
    title = dryv.Port(Text)


Pick = dryv.Workflow(inputs=Inputs, outputs=Outputs)
title = Pick.input(Inputs.request).field(Request.items).item(1).field(Item.title)


# A field-port operation consumes the scalar path, without a manufactured schema input.
class EchoInput(dryv.Input):
    title = dryv.Field(Text)


Forward = domain.operation("Forward", dryv.Operation(input=EchoInput, output=Text))
call = dryv.Call(Forward).input(Forward.input.field(EchoInput.title), title)
Pick.step("forward", call).start(call).output(Outputs.title, call.output(Forward.output))
domain.workflow("Pick", Pick)


class Database(dryv.Stores):
    main = dryv.Store("main", execution_namespace="arraypaths_execution")


app = (
    dryv.App("arraypaths")
    .groups(domain)
    .stores(Database)
    .provides(Forward)
    .access(StoreAccess(read=True, write=True))
    .execution(None, Pick)
)
