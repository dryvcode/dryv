"""The complete stored-read comparison vocabulary with typed parameter handles."""

from enum import Enum

from dryv.author import dryv
from dryv.author.query import AllOf, AnyOf, Not

domain = dryv.Group("querymatrix")
Id = domain.property("Id", dryv.Property.string.uuid())
Text = domain.property("Text", dryv.Property.string())
Count = domain.property("Count", dryv.Property.integer())
Flag = domain.property("Flag", dryv.Property.boolean())
Date = domain.property("Date", dryv.Property.temporal.date())


class Status(Enum):
    OPEN = "open"
    CLOSED = "closed"


State = domain.property("State", dryv.Property.enum(Status))


@domain.schema("Item", role=dryv.SchemaRole.ENTITY)
class Item(dryv.Schema):
    id = dryv.Field(Id)
    title = dryv.Field(Text)
    score = dryv.Field(Count).nullable()
    active = dryv.Field(Flag)
    created = dryv.Field(Date)
    state = dryv.Field(State)

    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(storage=dryv.Storage("items"))


class Search(dryv.Parameters):
    id = dryv.Parameter(Id)
    title = dryv.Parameter(Text, optional=True)
    score = dryv.Parameter(Count)
    active = dryv.Parameter(Flag)
    created = dryv.Parameter(Date)


Compared = domain.read(
    "Compared",
    dryv.Read(Item)
    .most(100)
    .params(Search)
    .select(Item.id, Item.title)
    .where(
        lambda row, args: (
            row.field(Item.title).compare("starts-with", args.field(Search.title)),
            row.field(Item.score).compare("less-than", args.field(Search.score)),
            row.field(Item.score).compare("less-than-or-equal", args.field(Search.score)),
            row.field(Item.score).compare("greater-than", args.field(Search.score)),
            row.field(Item.score).compare("greater-than-or-equal", args.field(Search.score)),
            row.field(Item.active).equal(args.field(Search.active)),
            row.field(Item.created).compare("greater-than", args.field(Search.created)),
            row.field(Item.score).null(False),
            row.field(Item.state).literal(Status.OPEN),
        )
    ),
)
Conditioned = domain.read(
    "Conditioned",
    dryv.Read(Item)
    .most(100)
    .params(Search)
    .select(Item.id)
    .where(
        lambda row, args: (
            AnyOf(
                AllOf(
                    row.field(Item.title).contains(args.field(Search.title)),
                    row.field(Item.title).ends(args.field(Search.title)),
                ),
                Not(row.field(Item.score).not_equal(args.field(Search.score))),
            ),
        )
    ),
)
ById = domain.read(
    "ById",
    dryv.Read(Item)
    .params(Search)
    .select(Item.id)
    .where(lambda row, args: (row.field(Item.id).equal(args.field(Search.id)),))
    .zero_or_one(),
)


class Database(dryv.Stores):
    main = dryv.Store("main")


app = dryv.App("querymatrix").groups(domain).stores(Database)
