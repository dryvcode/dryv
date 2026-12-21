"""Schema and projection computations use schema references, never synthetic properties."""

from dryv.author import dryv
from dryv.author.access import StoreAccess

domain = dryv.Group("objectcomputation")
Id = domain.property("Id", dryv.Property.string.uuid())
Title = domain.property("Title", dryv.Property.string())


@domain.schema("Details")
class Details(dryv.Schema):
    title = dryv.Field(Title)


@domain.schema("Item", role=dryv.SchemaRole.ENTITY)
class Item(dryv.Schema):
    id = dryv.Field(Id)
    title = dryv.Field(Title)
    details = dryv.Field(Details)

    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(storage=dryv.Storage("items"))


@domain.projection("Card", source=Item, purpose=dryv.ProjectionPurpose.CUSTOM)
class Card(dryv.Schema):
    title = dryv.Field.project(Item.title)


Selected = domain.projection(
    "Selected",
    dryv.Projection(Item).purpose(dryv.ProjectionPurpose.CUSTOM).pick(Item.id, Item.title),
)


class ItemContext(dryv.Context):
    record = dryv.slot(Item)


class CardContext(dryv.Context):
    card = dryv.slot(Card)


class SelectedContext(dryv.Context):
    selected = dryv.slot(Selected)


ItemOf = domain.computation(
    "ItemOf",
    contexts=ItemContext,
    output=Item,
    build=lambda context: context.field(ItemContext.record),
)
DetailsOf = domain.computation(
    "DetailsOf",
    contexts=ItemContext,
    output=Details,
    build=lambda context: context.field(ItemContext.record).field(Item.details),
)
CardOf = domain.computation(
    "CardOf",
    contexts=CardContext,
    output=Card,
    build=lambda context: context.field(CardContext.card),
)
SelectedOf = domain.computation(
    "SelectedOf",
    contexts=SelectedContext,
    output=Selected,
    build=lambda context: context.field(SelectedContext.selected),
)


@dryv.shape(source=Item)
class ItemView(dryv.Shape):
    id = dryv.column(Item.id)
    details = dryv.computed(DetailsOf)


Items = domain.read("Items", dryv.Read(Item).most(100).select(ItemView))


def copy_item(tx: dryv.Transaction[Item]) -> dryv.Result[Item]:
    item = tx.evaluate("item", ItemOf, dryv.bind(ItemContext.record, tx.input))
    return dryv.result(Item, item)


def copy_card(tx: dryv.Transaction[Card]) -> dryv.Result[Card]:
    card = tx.evaluate("card", CardOf, dryv.bind(CardContext.card, tx.input))
    return dryv.result(Card, dryv.bind(Card.title, card.field(Card.title)))


def copy_selected(tx: dryv.Transaction[dryv.Schema]) -> dryv.Result[dryv.Schema]:
    selected = tx.evaluate("selected", SelectedOf, dryv.bind(SelectedContext.selected, tx.input))
    return dryv.result(Selected, selected)


CopyItem = domain.transaction("CopyItem", input=Item, output=Item, read_only=True, steps=copy_item)
CopyCard = domain.transaction("CopyCard", input=Card, output=Card, read_only=True, steps=copy_card)
CopySelected = domain.transaction(
    "CopySelected", input=Selected, output=Selected, read_only=True, steps=copy_selected
)


class Database(dryv.Stores):
    main = dryv.Store("main")


app = dryv.App("objectcomputation").groups(domain).stores(Database).access(StoreAccess(read=True))
