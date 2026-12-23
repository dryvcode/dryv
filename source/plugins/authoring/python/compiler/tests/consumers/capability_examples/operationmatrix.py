"""Operation contracts, failures and emissions remain separate from implementations."""

from dryv.author import dryv
from dryv.author.http.status import BAD_REQUEST, CONFLICT
from dryv.author.operation import Input
from dryv.author.operation import OperationValue as Operation
from dryv.author.schema import Field, Schema

operations = dryv.Group("operationmatrix")
commands = operations.feature("Commands")
Id = operations.property("Id", dryv.Property.string.uuid())
Text = operations.property("Text", dryv.Property.string())


class Database(dryv.Stores):
    main = dryv.Store("main")


@operations.schema("Request", role=dryv.SchemaRole.ENTITY)
class Request(Schema):
    id = Field(Id)
    title = Field(Text)
    facets = dryv.Storage("requests", identity=(id,))


@operations.schema("Response")
class Response(Schema):
    id = Field(Id)
    title = Field(Text)


class Search(Input):
    term = Field(Text)


class Actor(dryv.Context):
    id = dryv.slot(Id)


Allowed = operations.expression("Allowed", dryv.expression.value(True))
Member = operations.policy("Member", provides=Actor, rule=Allowed)
Invalid = (
    operations.failure("Invalid", "INVALID", payload=Text)
    .tags("public")
    .notes(dryv.Note.Kind.ADVICE, "Correct the input")
)
Conflict = operations.failure("Conflict", "CONFLICT", payload=Response)
Rejected = operations.failure("Rejected", "REJECTED", description="A rejected request")
Errors = dryv.FailureProfile().http(dryv.map_failure(Invalid, BAD_REQUEST))
Writes = (
    dryv.FailureProfile()
    .database(dryv.database_failure("unique", Conflict, constraint="UniqueTitle"))
    .http(dryv.map_failure(Conflict, CONFLICT))
)
commands.failure_defaults(Errors, writes=Writes)

Noop = operations.operation("Noop", Operation())
Receive = operations.operation("Receive", Operation(input=Request))
Scalar = operations.operation(
    "Scalar", Operation(output=Text).role(dryv.OperationRole.DETAIL).cache(ttl=60)
)
SchemaResult = operations.operation("SchemaResult", Operation(output=Response))
ArrayResult = operations.operation(
    "ArrayResult",
    Operation(output=Response, array=True).role(dryv.OperationRole.LIST).cache(ttl=60),
)
ScalarArray = operations.operation("ScalarArray", Operation(output=Text, array=True))
FieldInput = operations.operation("FieldInput", Operation(input=Search, output=Text))

Write = commands.operation(
    "Write",
    Operation(input=Request, output=Response)
    .role(dryv.OperationRole.UPDATE)
    .description("Update the resource")
    .tags("commands")
    .notes(dryv.Note.Kind.ADVICE, "Provided by an application implementation")
    .authenticated()
    .mode("sync")
    .timeout(15)
    .rate_limit(limit=30, window=60, key=dryv.trusted("client_address"))
    .retry(max_attempts=3, backoff=2)
    .audit()
    .transactional()
    .requires(Member)
    .failures(Invalid, Conflict, Rejected)
    .check(Allowed, Rejected)
    .effects(reads=True, writes=True, transaction=dryv.Participation.PARTICIPANT),
)
Write.scope(Request.id, Member, Actor.id).idempotent_by(
    Write.input.field(Request.id), boundary=Member.field(Actor.id), retention=3600
)
Read = operations.operation(
    "Read", Operation(input=Request, output=Response).role(dryv.OperationRole.DETAIL).cache(ttl=60)
)
Write.invalidates(Read, Scalar, ArrayResult)
Async = operations.operation("Async", Operation().async_().effects(external=True))
Profiled = operations.operation("Profiled", Operation().use_failures(Errors, Writes))
Mapped = operations.operation(
    "Mapped",
    Operation()
    .failures(Rejected)
    .database_failures(dryv.database_failure("check", Rejected, field=Request.title)),
)

Changed = operations.event("Changed", dryv.Event(payload=Response).delivery(dryv.GUARANTEED))
Ping = operations.event("Ping", dryv.Event().delivery(dryv.GUARANTEED))
TitleChanged = operations.event("TitleChanged", dryv.Event(payload=Text).delivery(dryv.GUARANTEED))
Write.emits(Changed, Ping).emission(Changed, dryv.Emission.output(Write.output))
Receive.emission(TitleChanged, dryv.Emission.input(Receive.input.field(Request.title)))
Noop.emits(Ping)
PublishScalar = operations.operation("PublishScalar", Operation(output=Text))
PublishScalar.emission(TitleChanged, dryv.Emission.output(PublishScalar.output))


@operations.schema("Batch")
class Batch(Schema):
    items = Field(Response).array()


BatchChanged = operations.event("BatchChanged", dryv.Event(payload=Batch).delivery(dryv.GUARANTEED))
PublishArray = operations.operation("PublishArray", Operation(output=Response, array=True))
PublishArray.emission(
    BatchChanged,
    dryv.Emission.object(
        Batch, dryv.Emission.bind(Batch.items, dryv.Emission.output(PublishArray.output))
    ),
)
PublishLiteral = operations.operation("PublishLiteral", Operation())
PublishLiteral.emission(TitleChanged, dryv.Emission.literal("updated"))
ActorChanged = operations.event("ActorChanged", dryv.Event(payload=Id).delivery(dryv.GUARANTEED))
PublishPolicy = operations.operation("PublishPolicy", Operation().requires(Member))
PublishPolicy.emission(ActorChanged, dryv.Emission.policy(Member, Actor.id))
# Registration alone does not provide any implementation or access grant.

for name, role in (
    ("CreateRole", dryv.OperationRole.CREATE),
    ("DeleteRole", dryv.OperationRole.DELETE),
    ("DetailRole", dryv.OperationRole.DETAIL),
    ("ListRole", dryv.OperationRole.LIST),
    ("SearchRole", dryv.OperationRole.SEARCH),
    ("ValidateRole", dryv.OperationRole.VALIDATE),
    ("TransformRole", dryv.OperationRole.TRANSFORM),
    ("ActionRole", dryv.OperationRole.ACTION),
):
    operations.operation(name, Operation().role(role))

app = dryv.App("operationmatrix").groups(operations).stores(Database)
