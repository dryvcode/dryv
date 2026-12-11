"""Minimal Python authoring input for the portable generation journey."""

from dryv.author import dryv
from dryv.author.schema import Field, Schema

demo = dryv.Group("demo")
Name = demo.property("Name", dryv.Property.string())


@demo.schema("User")
class User(Schema):
    name = Field(Name)


app = dryv.App("runtime-compat").groups(demo)
