"""Named schemas and composites retain typed, present-object paths across contracts."""

from dryv.author import dryv
from dryv.author.access import StoreAccess

domain = dryv.Group("structured")
Text = domain.property("Text", dryv.Property.string())


class Country(dryv.Composite):
    code = dryv.Field(Text)


CountryValue = domain.property(
    "Country", dryv.Property.composite(Country).description("Country code")
)


class Address(dryv.Composite):
    city = dryv.Field(Text)
    country = dryv.Field(CountryValue)


AddressValue = domain.property("Address", dryv.Property.composite(Address).tags("address"))


@domain.schema("Account")
class Account(dryv.Schema):
    address = dryv.Field(AddressValue)


@domain.schema("Request")
class Request(dryv.Schema):
    account = dryv.Field(Account)


@domain.schema("Result")
class Result(dryv.Schema):
    code = dryv.Field(Text)


class CodeInput(dryv.Input):
    code = dryv.Field(Text)


class Check(dryv.Context):
    request = dryv.slot(Request)


InRegion = domain.expression(
    "InRegion",
    contexts=Check,
    build=lambda context: dryv.expression.equal(
        context.field(Check.request)
        .field(Request.account)
        .field(Account.address)
        .field(Address.country)
        .field(Country.code),
        dryv.expression.value("KE"),
    ),
)
AddressOf = domain.computation(
    "AddressOf",
    contexts=Check,
    output=AddressValue,
    build=lambda context: (
        context.field(Check.request).field(Request.account).field(Account.address)
    ),
)
Invalid = domain.failure("Invalid", "OUTSIDE_REGION")
Lookup = domain.operation(
    "Lookup",
    dryv.Operation(input=Request, output=AddressValue).effects(
        reads=True, transaction=dryv.Participation.PARTICIPANT
    ),
)
Echo = domain.operation(
    "Echo",
    dryv.Operation(input=CodeInput, output=Text).effects(
        reads=True, transaction=dryv.Participation.PARTICIPANT
    ),
)


def steps(tx: dryv.Transaction[Request]) -> dryv.Result[Result]:
    tx.require(InRegion, Invalid, dryv.bind(Check.request, tx.input))
    address = tx.call("lookup", Lookup, dryv.bind(Request.account, tx.input.field(Request.account)))
    code = address.field(Address.country).field(Country.code)
    echoed = tx.call("echo", Echo, dryv.bind(CodeInput.code, code))
    return dryv.result(Result, dryv.bind(Result.code, echoed))


CodePlan = domain.transaction("CodePlan", input=Request, output=Result, steps=steps)


def direct_steps(tx: dryv.Transaction[Request]) -> dryv.Result[Result]:
    address = tx.evaluate("address", AddressOf, dryv.bind(Check.request, tx.input))
    return dryv.result(
        Result, dryv.bind(Result.code, address.field(Address.country).field(Country.code))
    )


DirectCodePlan = domain.transaction(
    "DirectCodePlan", input=Request, output=Result, steps=direct_steps
)


class Inputs(dryv.Ports):
    request = dryv.Port(Request)


class Outputs(dryv.Ports):
    code = dryv.Port(Text)


CodeFlow = dryv.Workflow(inputs=Inputs, outputs=Outputs)
lookup = dryv.Call(Lookup).input(Lookup.input, CodeFlow.input(Inputs.request))
code = lookup.output(Lookup.output).field(Address.country).field(Country.code)
echo = dryv.Call(Echo).input(Echo.input.field(CodeInput.code), code)
CodeFlow.step("lookup", lookup).step("echo", echo).start(lookup).transition(lookup, echo)
CodeFlow.output(Outputs.code, echo.output(Echo.output))
domain.workflow("CodeFlow", CodeFlow)


AddressChanged = domain.event(
    "AddressChanged", dryv.Event(payload=AddressValue).delivery(dryv.GUARANTEED)
)


class CityInput(dryv.Ports):
    city = dryv.Port(Text)


AddressFlow = dryv.Workflow(inputs=CityInput, outputs=Outputs)
changed = dryv.Wait(AddressChanged).match(Address.city, AddressFlow.input(CityInput.city))
AddressFlow.step("changed", changed).start(changed)
AddressFlow.output(Outputs.code, changed.payload().field(Address.country).field(Country.code))
domain.workflow("AddressFlow", AddressFlow)


class Database(dryv.Stores):
    main = dryv.Store("main")


# Contracts only: no records are instantiated and no lookup, workflow or authorization executes.
app = (
    dryv.App("structured")
    .groups(domain)
    .stores(Database)
    .provides(Lookup, Echo)
    .access(StoreAccess(read=True))
)
