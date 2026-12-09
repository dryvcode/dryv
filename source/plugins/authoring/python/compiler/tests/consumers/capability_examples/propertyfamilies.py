"""Named value contracts, typed alternatives and explicit normalization metadata."""

from dryv.author.app import App
from dryv.author.group import Group
from dryv.author.property import Normalize, Property
from dryv.author.schema import Field, Schema

shared = Group("shared")
domain = Group("profiles")


@shared.property("Name")
class Name(Property[str]):
    base = Property.string().normalize(Normalize.trim()).length(min=1, max=100)
    allowEmpty = base.derive().length(min=0)
    untrimmed = base.derive().normalize(None)


@shared.property("Count")
class Count(Property[int]):
    base = Property.integer().range(min=0)
    positive = base.derive().range(min=1)


@shared.property("LongText")
class LongText(Property[str]):
    base = Property.string().length(max=1000)


@domain.schema("Profile")
class Profile(Schema):
    name = Field(Name).required()
    nickname = Field(Name.allowEmpty).optional()
    previousName = Field(Name).nullable()
    description = Field(LongText).optional()
    attempts = Field(Count)
    quantity = Field(Count.positive)


app = App("property-families").groups(shared, domain)
