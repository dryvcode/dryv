"""A small contract; handlers and persistence remain application responsibilities."""

from dryv.author.app import App
from dryv.author.group import Group
from dryv.author.http import Http, body, respond
from dryv.author.operation import Operation
from dryv.author.operation import helpers as oh
from dryv.author.property import Property
from dryv.author.schema import Field, Schema

accounts = Group("accounts")
Name = accounts.property("Name", Property.string().length(min=1, max=100))


@accounts.schema("User")
class User(Schema):
    name = Field(Name)


users = accounts.feature("Users")
CreateUser = users.operation("CreateUser", Operation(input=User, output=User))
CreateUser.facets(
    oh.Facets(
        http=Http.post("/users")
        .input(CreateUser.input, body())
        .output(CreateUser.output, respond(201))
    )
)
app = App("quickstart").groups(accounts).provides(CreateUser)
