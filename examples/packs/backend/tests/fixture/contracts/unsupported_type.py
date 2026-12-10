"""A contract the pack must refuse: a union field."""

from dryv.author import dryv
from dryv.author.schema import Field, Schema

library = dryv.Group("library")
# Two named alternatives; the pack has no Python mapping for unions.
Text = library.property("Text", dryv.Property.string())
Count = library.property("Count", dryv.Property.integer())
Either = library.property(
    "Either",
    dryv.Property.union(
        discriminant="kind", first=Text, second=Count, names=("text", "count")
    ),
)


# The field that generation must name.
@library.schema("Choice")
class Choice(Schema):
    value = Field(Either)


# The application that composes the group.
app = dryv.App("unsupported").groups(library)
