"""Transaction call/result shapes, explicit policy values and isolation contracts."""

from dryv.author import dryv
from dryv.author.operation import Input
from dryv.author.operation import OperationValue as Operation
from dryv.author.schema import Field, Schema
from dryv.author.transaction import Result, Transaction, bind, result

domain = dryv.Group("transactionmatrix")
Text = domain.property("Text", dryv.Property.string())
Count = domain.property("Count", dryv.Property.integer())


class Database(dryv.Stores):
    main = dryv.Store("main")
    audit = dryv.Store("audit")


@domain.schema("Details")
class Details(Schema):
    title = Field(Text)


@domain.schema("Request")
class Request(Schema):
    title = Field(Text)
    amount = Field(Count)
    details = Field(Details)


@domain.schema("Row")
class Row(Schema):
    title = Field(Text)


class Fields(Input):
    title = Field(Text)


class Profile(dryv.Composite):
    title = Field(Text)


ProfileValue = domain.property("ProfileValue", dryv.Property.composite(Profile))


class Actor(dryv.Context):
    title = dryv.slot(Text)


class Check(dryv.Context):
    amount = dryv.slot(Count)


Member = domain.policy("Member", provides=Actor)
Denied = domain.failure("Denied", "DENIED")
Positive = domain.expression(
    "Positive",
    contexts=Check,
    build=lambda env: dryv.expression.greater_than_or_equal(
        env.field(Check.amount), dryv.expression.value(0)
    ),
)
Next = domain.computation(
    "Next",
    contexts=Check,
    output=Count,
    build=lambda env: dryv.expression.add(env.field(Check.amount), dryv.expression.value(1)),
)

Noop = domain.operation("Noop", Operation().failures(Denied))
Scalar = domain.operation("Scalar", Operation(output=Text))
Object = domain.operation("Object", Operation(output=Row))
Array = domain.operation("Array", Operation(output=Row, array=True))
ScalarArray = domain.operation("ScalarArray", Operation(output=Text, array=True))
Consume = domain.operation("Consume", Operation(input=Request))
Echo = domain.operation("Echo", Operation(input=Request, output=Request))
ScalarFromSchema = domain.operation("ScalarFromSchema", Operation(input=Request, output=Text))
ScalarFromFields = domain.operation("ScalarFromFields", Operation(input=Fields, output=Text))
ArrayFromSchema = domain.operation(
    "ArrayFromSchema", Operation(input=Request, output=Row, array=True)
)
ArrayFromFields = domain.operation(
    "ArrayFromFields", Operation(input=Fields, output=Row, array=True)
)
ConsumeFields = domain.operation("ConsumeFields", Operation(input=Fields))
ObjectFromFields = domain.operation("ObjectFromFields", Operation(input=Fields, output=Row))
Composite = domain.operation("Composite", Operation(output=ProfileValue))
for operation in (
    Noop,
    Scalar,
    Object,
    Array,
    ScalarArray,
    Consume,
    Echo,
    ScalarFromSchema,
    ScalarFromFields,
    ArrayFromSchema,
    ArrayFromFields,
    ConsumeFields,
    ObjectFromFields,
    Composite,
):
    operation.effects(reads=True, transaction=dryv.Participation.PARTICIPANT)


@domain.schema("Response")
class Response(Schema):
    scalar = Field(Text)
    object = Field(Row)
    array = Field(Row).array()
    scalar_array = Field(Text).array()
    schema_scalar = Field(Text)
    field_scalar = Field(Text)
    schema_array = Field(Row).array()
    field_array = Field(Row).array()
    evaluated = Field(Count)
    policy = Field(Text)
    echo = Field(Request)
    field_object = Field(Row)
    composite = Field(ProfileValue)


def run(tx: Transaction[Request]) -> Result[Response]:
    tx.call("noop", Noop)
    tx.call("consume", Consume, tx.input)
    tx.call("consume_fields", ConsumeFields, bind(Fields.title, tx.input.field(Request.title)))
    field_object = tx.call(
        "field_object", ObjectFromFields, bind(Fields.title, tx.input.field(Request.title))
    )
    composite = tx.call("composite", Composite)
    scalar = tx.call("scalar", Scalar)
    object = tx.call("object", Object)
    array = tx.call("array", Array)
    scalar_array = tx.call("scalar_array", ScalarArray)
    echo = tx.call("echo", Echo, tx.input)
    schema_scalar = tx.call("schema_scalar", ScalarFromSchema, tx.input)
    field_scalar = tx.call(
        "field_scalar",
        ScalarFromFields,
        bind(Fields.title, tx.input.field(Request.details).field(Details.title)),
    )
    schema_array = tx.call("schema_array", ArrayFromSchema, tx.input)
    field_array = tx.call(
        "field_array", ArrayFromFields, bind(Fields.title, tx.input.field(Request.title))
    )
    amount = bind(Check.amount, tx.input.field(Request.amount))
    tx.require(Positive, Denied, amount)
    tx.branch("when_positive", Positive, amount, yes=lambda child: child.call("signal", Noop))
    tx.savepoint("recover", lambda child: child.call("attempt", Noop), recover=(Denied,))
    evaluated = tx.evaluate("next", Next, amount)
    return result(
        Response,
        bind(Response.scalar, scalar),
        bind(Response.field_object, field_object),
        bind(Response.composite, composite),
        bind(Response.object, object),
        bind(Response.array, array),
        bind(Response.scalar_array, scalar_array),
        bind(Response.echo, echo),
        bind(Response.schema_scalar, schema_scalar),
        bind(Response.field_scalar, field_scalar),
        bind(Response.schema_array, schema_array),
        bind(Response.field_array, field_array),
        bind(Response.evaluated, evaluated),
        bind(Response.policy, tx.policy(Member, Actor.title)),
    )


Plan = domain.transaction("Plan", input=Request, output=Response, steps=run)
Run = domain.operation(
    "Run", Operation(input=Request, output=Response).requires(Member).failures(Denied)
)
Run.query(Plan)


def identity(tx: Transaction[Request]) -> Result[Request]:
    tx.require(Positive, Denied, bind(Check.amount, tx.input.field(Request.amount)))
    return result(Request, tx.input)


for name, isolation in (
    ("Committed", dryv.Isolation.READ_COMMITTED),
    ("Repeatable", dryv.Isolation.REPEATABLE_READ),
    ("Serializable", dryv.Isolation.SERIALIZABLE),
    ("Snapshot", dryv.Isolation.SNAPSHOT),
):
    domain.transaction(
        name, input=Request, output=Request, steps=identity, isolation=isolation, read_only=True
    )
Audit = domain.transaction(
    "Audit",
    input=Request,
    output=Request,
    steps=identity,
    store=Database.audit,
    read_only=True,
)
app = dryv.App("transactionmatrix").groups(domain).stores(Database, default=Database.main)
