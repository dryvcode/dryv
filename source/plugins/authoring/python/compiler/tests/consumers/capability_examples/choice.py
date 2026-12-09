"""Named discriminated alternatives and a generic union, without inferred attributes."""

from dryv.author.app import App
from dryv.author.group import Group
from dryv.author.property import Composite, Property, Variant
from dryv.author.schema import Field
from dryv.author.type import Parameter, Type

choices = Group("uniontypes")
AddressKind = choices.property("AddressKind", Property.literal("address"))
EmailKind = choices.property("EmailKind", Property.literal("email"))
PickupKind = choices.property("PickupKind", Property.literal("pickup"))
Text = choices.property("Text", Property.string())


class Address(Composite):
    kind = Field(AddressKind)
    value = Field(Text)


class Email(Composite):
    kind = Field(EmailKind)
    value = Field(Text)


class Pickup(Composite):
    kind = Field(PickupKind)
    value = Field(Text)


Postal = choices.property("Address", Property.composite(Address))
Electronic = choices.property("Email", Property.composite(Email))
Collection = choices.property("Pickup", Property.composite(Pickup))
Destination = choices.property(
    "Destination",
    Property.union(
        discriminant="kind",
        members=(
            Variant("address", Postal),
            Variant("email", Electronic),
            Variant("pickup", Collection),
        ),
    ),
)
Missing = choices.property("Missing", Property.literal("missing"))
Item = Parameter("T")
Maybe = choices.generic(
    "Maybe",
    parameters=(Item,),
    body=Type.union(Type.parameter(Item), Type.ref(Missing)),
)
MaybeText = choices.property("MaybeText", Maybe.apply(Type.ref(Text)))
# Explicitly assembled alternatives retain canonical meaning; they do not create Python members.
app = App("uniontypes").groups(choices)
