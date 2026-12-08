"""Reusable structured values, nested modifiers and canonical generics."""

from authoring_preview.app import App
from authoring_preview.group import Group
from authoring_preview.property import Composite, Property
from authoring_preview.schema import Field
from authoring_preview.type import Parameter, Type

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
Item = Parameter("T", "The page item value")
Page = values.generic(
    "Page",
    parameters=(Item,),
    body=Type.object({"items": Type.parameter(Item).array(), "total": Type.ref(Count)}),
)
AddressPage = values.property("AddressPage", Page.apply(Type.ref(PostalAddress)))
# Dynamic applications have canonical meaning but promise no inferred Python attributes.
app = App("advanced").groups(values)
