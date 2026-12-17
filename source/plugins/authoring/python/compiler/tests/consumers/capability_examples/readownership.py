"""Read-local computations keep the schema context they were authored against."""

from dryv.author import dryv

domain = dryv.Group("readownership")
Id = domain.property("Id", dryv.Property.string.uuid())
Number = domain.property("Number", dryv.Property.integer())


class Database(dryv.Stores):
    main = dryv.Store("main")


@domain.schema("Base", abstract=True)
class Base(dryv.Schema):
    id = dryv.Field(Id)
    amount = dryv.Field(Number)


@domain.schema("Item", role=dryv.SchemaRole.ENTITY)
class Item(Base):
    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(storage=dryv.Storage("items"))


class ItemContext(dryv.Context):
    record = dryv.slot(Base)


Score = domain.computation(
    "Score",
    contexts=ItemContext,
    output=Number,
    build=lambda context: context.field(ItemContext.record).field(Base.amount),
)
Positive = domain.expression(
    "Positive",
    contexts=ItemContext,
    build=lambda context: dryv.expression.greater_than(
        context.field(ItemContext.record).field(Base.amount), dryv.expression.value(0)
    ),
)


@dryv.shape(source=Item)
class ItemView(dryv.Shape):
    id = dryv.column(Item.id)
    score = dryv.computed(Score)


Items = domain.read("Items", dryv.Read(Item).most(100).select(ItemView).rules(Positive))
app = dryv.App("readownership").groups(domain).stores(Database)
