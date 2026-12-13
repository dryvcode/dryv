from dryv.author import dryv
from dryv.author.schema import Field, Schema

users = dryv.Group("users")
Name = users.property("Name", dryv.Property.string())


@users.schema("User")
class User(Schema):
    name = Field(Name)


app = dryv.App("authored").groups(users)
