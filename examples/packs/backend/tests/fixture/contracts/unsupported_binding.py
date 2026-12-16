"""A contract the pack must refuse: a form parameter."""

from dryv.author import dryv
from dryv.author.http import Http, respond
from dryv.author.operation import Input
from dryv.author.operation import OperationValue as Operation
from dryv.author.schema import Field

library = dryv.Group("library")
files = library.feature("Files")
Text = library.property("Text", dryv.Property.string())


# The operation's input.
class Upload(Input):
    name = Field(Text)


# An operation reachable only through a form post.
Send = files.operation("Send", Operation(input=Upload, output=Text))
Send.facets(
    dryv.OperationFacets(
        http=Http.post("/files")
        .input(form=Upload.name)
        .output(Send.output, respond(200))
    )
)

# The application that provides the operation.
app = dryv.App("unsupported").groups(library).provides(Send)
