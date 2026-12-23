"""Inheritance, schema metadata, all projection purposes and opaque projected values."""

from __future__ import annotations

from dryv.author import dryv
from dryv.author.schema import Field, Schema
from dryv.author.schema import helpers as sh
from dryv.author.schema.purpose import CREATE, CUSTOM, EDIT, FIND, READ
from dryv.author.type import Parameter, Type

schemas = dryv.Group("schemacontracts")
records = schemas.feature("Records")
Text = schemas.property("Text", dryv.Property.string())
Id = schemas.property("Id", dryv.Property.string.uuid())
Allowed = schemas.expression("Allowed", dryv.expression.value(True))
Reader = schemas.policy("Reader", rule=Allowed)
Writer = schemas.policy("Writer", rule=Allowed)


class Database(dryv.Stores):
    main = dryv.Store("main")


@schemas.schema("Identity", abstract=True, role=dryv.SchemaRole.VALUE)
class Identity(Schema):
    id = Field(Id).system()

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(storage=dryv.Storage().identity(cls.id))


@schemas.schema("Named", abstract=True)
class Named(Identity):
    title = Field(Text).find(filter=(dryv.Filter.EQUAL,))

    @classmethod
    def title_field(cls) -> Field[str]:
        """An author helper; not executable application behavior."""
        return cls.title


@records.schema(
    "User",
    role=dryv.SchemaRole.ENTITY,
    description="A named account",
    tags=("public",),
    examples=(
        {
            "id": "00000000-0000-4000-8000-000000000001",
            "title": "Ada",
            "secret": "private",
            "created": "today",
            "maybe": None,
            "labels": [],
        },
    ),
    notes=(dryv.Note(dryv.Note.Kind.ADVICE, "Use a display title"),),
)
class User(Named):
    secret = Field(Text).policy(read=Reader, write=Writer)
    created = Field(Text).fixed()
    maybe = Field(Text).nullable()
    labels = Field(Text).array()

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(storage=dryv.Storage("users"))


@records.projection(
    "UserRead",
    source=User,
    purpose=READ,
    policies=(Reader,),
    description="Readable account",
    examples=({"display": "Ada"},),
)
class UserRead(Schema):
    display = Field.project(User.title)
    secret = Field.project(User.secret).optional()


@records.projection("UserCreate", source=User, purpose=CREATE, examples=({"title": "Ada"},))
class UserCreate(Schema):
    title = Field.project(User.title)
    created = Field.project(User.created).optional()


@records.projection("UserEdit", source=User, purpose=EDIT)
class UserEdit(Schema):
    title = Field.project(User.title).optional()


@records.projection("UserFind", source=User, purpose=FIND)
class UserQuery(Schema):
    title = Field.project(User.title).optional()


@records.projection("UserCustom", source=User, purpose=CUSTOM)
class UserCustom(Schema):
    label = Field.project(User.title).nullable().optional()


Picked = records.projection(
    "Picked",
    dryv.Projection(User).purpose(READ).pick(User.title).rename(User.title, "display"),
    description="An opaque builder projection",
    tags=("read",),
    examples=({"display": "Ada"},),
)
ProjectedRecord = records.property("ProjectedRecord", dryv.Property.record(Text, Picked))
ProjectedTuple = records.property("ProjectedTuple", dryv.Property.tuple(Picked))
ProjectedPair = records.property("ProjectedPair", dryv.Property.tuple(Text, Picked))
ProjectedFirst = records.property("ProjectedFirst", dryv.Property.tuple(Picked, Text))
ProjectedBoth = records.property("ProjectedBoth", dryv.Property.tuple(Picked, Picked))
ProjectedMany = records.property("ProjectedMany", dryv.Property.tuple(Text, Picked, Picked))
Item = Parameter("Item")
ProjectionContainer = records.generic(
    "ProjectionContainer",
    parameters=(Item,),
    body=Type.tuple(Type.ref(Picked), Type.parameter(Item)),
)
ProjectedType = records.property("ProjectedType", ProjectionContainer.apply(Type.ref(Text)))

Omitted = records.projection(
    "Omitted",
    dryv.Projection(User).purpose(READ).omit(User.id).policies(Reader),
)
ArrayOverride = records.projection(
    "ArrayOverride",
    dryv.Projection(User)
    .purpose(CUSTOM)
    .pick(User.maybe)
    .usage(User.maybe, optional=False, nullable=False, array=sh.Array(min=1, max=3)),
)
ExactArray = records.projection(
    "ExactArray",
    dryv.Projection(User)
    .purpose(CUSTOM)
    .pick(User.title)
    .usage(User.title, array=sh.Array(exact=2)),
)
RemoveArray = records.projection(
    "RemoveArray",
    dryv.Projection(User).purpose(CUSTOM).pick(User.labels).usage(User.labels, array=False),
)


@records.schema("Envelope")
class Envelope(Schema):
    selected = Field(Picked)
    batch = Field(Picked).array(min=1)


class SelectionContext(dryv.Context):
    request = dryv.slot(Envelope)


Selection = records.computation(
    "Selection",
    contexts=SelectionContext,
    output=Picked,
    build=lambda context: context.field(SelectionContext.request).field(Envelope.selected),
)


def forward(tx: dryv.Transaction[Envelope]) -> dryv.Result[Schema]:
    selected = tx.evaluate("selected", Selection, dryv.bind(SelectionContext.request, tx.input))
    return dryv.result(Picked, selected)


Forward = records.transaction(
    "Forward", input=Envelope, output=Picked, steps=forward, read_only=True
)

# A query-derived class declares no inferred Python fields.
Names = records.read("Names", dryv.Read(User).most(100).select(User.title))


@records.schema("NamesResult", query=Names)
class NamesResult(Schema):
    pass


@records.schema("Address", role=dryv.SchemaRole.ENTITY)
class Address(Schema):
    id = Field(Id)
    street = Field(Text)
    facets = dryv.Storage("addresses", identity=(id,))


@records.schema("Contact", role=dryv.SchemaRole.ENTITY)
class Contact(Schema):
    address = Field(Id)
    facets = dryv.Storage("contacts")
    owner_id = Field(Id)

    @classmethod
    def relations(cls) -> tuple[dryv.Relation, ...]:
        return (dryv.relation(cls.owner_id, User.id), dryv.relation(cls.address, Address.id))


@dryv.shape(source=User)
class UserShape(dryv.Shape):
    display = dryv.column(User.title)


@dryv.shape(source=Address)
class AddressShape(dryv.Shape):
    street = dryv.column(Address.street)


@dryv.shape(source=Contact)
class ContactShape(dryv.Shape):
    owner = dryv.related(Contact.owner_id, UserShape)
    address = dryv.related(Contact.address, AddressShape)


Contacts = records.read("Contacts", dryv.Read(Contact).most(100).select(ContactShape))


@records.schema("ContactOwners", query=Contacts, selection=(ContactShape.owner,))
class ContactOwners(Schema):
    pass


@records.schema("ContactAddresses", query=Contacts, selection=(ContactShape.address,))
class ContactAddresses(Schema):
    pass


NamedObject = records.generic(
    "NamedObject",
    parameters=(Item,),
    body=Type.object({"value": Type.parameter(Item)}),
)
TextObject = records.property("TextObject", NamedObject.apply(Type.ref(Text)))


@records.schema("GenericEnvelope", role=dryv.SchemaRole.ENTITY)
class GenericEnvelope(Schema):
    payload = Field(TextObject)
    facets = dryv.Storage("envelopes")


Payloads = records.read(
    "Payloads", dryv.Read(GenericEnvelope).most(100).select(GenericEnvelope.payload)
)


@records.schema("GenericPayload", query=Payloads)
class GenericPayload(Schema):
    pass


@records.schema("Value", role=dryv.SchemaRole.VALUE)
class Value(Schema):
    text = Field(Text)


@records.schema("Request", role=dryv.SchemaRole.REQUEST)
class Request(Schema):
    text = Field(Text)


@records.schema("Response", role=dryv.SchemaRole.RESPONSE)
class Response(Schema):
    text = Field(Text)


@records.schema("Command", role=dryv.SchemaRole.COMMAND)
class Command(Schema):
    text = Field(Text)


@records.schema("Query", role=dryv.SchemaRole.FIND)
class Query(Schema):
    text = Field(Text)


@records.schema("Filter", role=dryv.SchemaRole.FILTER)
class Filter(Schema):
    text = Field(Text)


@records.schema("Event", role=dryv.SchemaRole.EVENT)
class Event(Schema):
    text = Field(Text)


@records.schema("ViewModel", role=dryv.SchemaRole.VIEW_MODEL)
class ViewModel(Schema):
    text = Field(Text)


@records.schema("Config", role=dryv.SchemaRole.CONFIG)
class Config(Schema):
    text = Field(Text)


app = dryv.App("schemacontracts").groups(schemas).stores(Database)
