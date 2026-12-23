"""Explicit transport mappings preserve operation contracts and implementation promises."""

from dryv.author import dryv, http
from dryv.author.facets import RestOf
from dryv.author.http import Http
from dryv.author.http.status import BAD_REQUEST, OK
from dryv.author.operation import Input
from dryv.author.operation import OperationValue as Operation
from dryv.author.rpc import Rpc
from dryv.author.schedule import Daily, Interval, Schedule
from dryv.author.websocket import WebSocket

domain = dryv.Group("interfacematrix")
transport_feature = domain.feature("Transport")
Text = domain.property("Text", dryv.Property.string())


@domain.schema("Message")
class Message(dryv.Schema):
    id = dryv.Field(Text)
    title = dryv.Field(Text)


class SearchInput(Input):
    id = dryv.Field(Text)
    term = dryv.Field(Text)
    token = dryv.Field(Text)
    session = dryv.Field(Text)


Invalid = domain.failure("Invalid", "INVALID", payload=Message)
Echo = transport_feature.operation(
    "Echo", Operation(input=Message, output=Message).failures(Invalid)
)
Echo.facets(
    dryv.OperationFacets(
        http=Http.post("/messages")
        .description("Explicit whole-schema body and response")
        .req(body=RestOf(Message))
        .res(
            OK,
            headers=(
                http.response_header("X-Id", field=Message.id),
                http.response_header("X-Service", value="messages"),
            ),
            media=(http.json(), http.xml()),
        )
        .failure(
            Invalid,
            status=BAD_REQUEST,
            representation=http.representation("json", "application/problem+json"),
        ),
        websocket=WebSocket("/messages").description("Message channel contract"),
        rpc=Rpc("messages.echo").description("Explicit RPC method"),
    )
)
Search = transport_feature.operation(
    "Search", Operation(input=SearchInput, output=Message, array=True)
)
Search.facets(
    dryv.OperationFacets(
        http=Http.get("/messages/{id}")
        .input(
            query=http.named(SearchInput.term, "q"),
            headers=http.named(SearchInput.token, "X-Token"),
            cookies=http.named(SearchInput.session, "session"),
        )
        .res(OK, media=(http.json(), http.csv()))
    )
)
ObjectSearch = transport_feature.operation("ObjectSearch", Operation(input=Message, output=Message))
ObjectSearch.facets(
    dryv.OperationFacets(http=Http.get("/object-search").req(query=RestOf(Message)).res(OK))
)
FieldSearch = transport_feature.operation("FieldSearch", Operation(input=Message, output=Message))
FieldSearch.facets(
    dryv.OperationFacets(
        http=Http.get("/field-search").input(query=[Message.id, Message.title]).res(OK)
    )
)


class TextInput(Input):
    value = dryv.Field(Text)


Form = transport_feature.operation("Form", Operation(input=TextInput, output=Text))
Form.facets(
    dryv.OperationFacets(
        http=Http.post("/form").input(form=TextInput.value).res(OK, media=http.text())
    )
)
Multipart = transport_feature.operation("Multipart", Operation(input=TextInput, output=Text))
Multipart.facets(
    dryv.OperationFacets(
        http=Http.post("/multipart")
        .input(multipart=http.named(TextInput.value, "attachment"))
        .res(OK, media=http.bytes_())
    )
)
Stream = transport_feature.operation("Stream", Operation(output=Text))
Stream.facets(dryv.OperationFacets(http=Http.get("/events").res(OK, media=http.event_stream())))
Binary = transport_feature.operation("Binary", Operation(input=TextInput, output=Text))
Binary.facets(
    dryv.OperationFacets(
        http=Http.put("/binary")
        .input(body=TextInput.value)
        .res(299, media=http.bytes_("application/octet-stream"))
    )
)

# No-port operations preserve absent ports. Facets do not manufacture contracts.
for name, transport in (
    ("Patch", Http.patch("/patch")),
    ("Delete", Http.delete("/delete")),
    ("Head", Http.head("/head")),
    ("Options", Http.options("/options")),
    ("Trace", Http.trace("/trace")),
):
    transport_feature.operation(name, Operation()).facets(dryv.OperationFacets(http=transport))
Tick = transport_feature.operation("Tick", Operation())
Tick.facets(dryv.OperationFacets(schedule=Schedule(Interval(60)).description("Interval contract")))
DailyTask = transport_feature.operation("DailyTask", Operation())
DailyTask.facets(dryv.OperationFacets(schedule=Schedule(Daily(9, 30, "Africa/Nairobi"))))
DefaultRpc = transport_feature.operation("DefaultRpc", Operation())
DefaultRpc.facets(dryv.OperationFacets(rpc=Rpc()))
app = dryv.App("interfacematrix").groups(domain)
