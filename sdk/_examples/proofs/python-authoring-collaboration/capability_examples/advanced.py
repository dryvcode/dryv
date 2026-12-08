"""Reusable structured values, nested modifiers and canonical generics."""

from enum import Enum

from dryv.author import dryv
from dryv.author.app import App
from dryv.author.group import Group
from dryv.author.property import Composite, Member, Property
from dryv.author.schema import Field, Invariant, Schema
from dryv.author.type import Parameter, Type

values = Group("advanced")
Text = values.property("Text", Property.string().length(min=1))
Count = values.property("Count", Property.number.uint16())
Created = values.property("Created", Property.temporal.instant().precision("millisecond").past())


class Address(Composite):
    street = Field(Text)
    building = Field(Count).optional()


PostalAddress = values.property("PostalAddress", Property.composite(Address))
Labels = values.property("Labels", Property.record(Text, Count))
Coordinate = values.property("Coordinate", Property.tuple(Count, Count))
Single = values.property("Single", Property.tuple(Text))
AddressTuple = values.property("AddressTuple", Property.tuple(Text, Count, PostalAddress))
Item = Parameter("T", "The page item value")
Page = values.generic(
    "Page",
    parameters=(Item,),
    body=Type.object({"items": Type.parameter(Item).array(), "total": Type.ref(Count)}),
)
AddressPage = values.property("AddressPage", Page.apply(Type.ref(PostalAddress)))
# Dynamic applications have canonical meaning but promise no inferred Python attributes.


class Publication(Enum):
    DRAFT = "draft"
    PUBLISHED = "published"


PublicationState = values.property(
    "PublicationState",
    Property.enum(Publication, members=(Member(Publication.DRAFT, title="Draft"),)).ordered(),
)
Price = values.property("Price", Property.number.money(currency="KES", precision=18, scale=2))
Cents = values.property("Cents", Property.number.money(currency="KES", minor_units=True))


@values.schema("Stock")
class Stock(Schema):
    quantity = Field(Count)

    @classmethod
    def invariants(cls) -> tuple[Invariant, ...]:
        return (Invariant("Positive", Positive, message="Quantity must be positive"),)


class QuantityCheck(dryv.Context):
    value = dryv.slot(Stock)


Positive = values.expression(
    "Positive",
    contexts=QuantityCheck,
    build=lambda context: dryv.expression.greater_than(
        context.field(QuantityCheck.value).field(Stock.quantity), dryv.expression.value(0)
    ),
)


@values.schema("Location")
class Location(Schema):
    point = Field.geometry(shape=dryv.GeometryKind.POINT, srid=4326)
    imported = Field.unknown()
    extra = Field.dynamic().optional()


app = App("advanced").groups(values)
