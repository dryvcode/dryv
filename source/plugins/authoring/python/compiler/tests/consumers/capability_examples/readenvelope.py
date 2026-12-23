"""Explicit named read parameters and typed result-envelope mappings."""

from dryv.author import dryv
from dryv.author.operation import Input
from dryv.author.operation import OperationValue as Operation
from dryv.author.query import Parameter, Parameters
from dryv.author.read import Read
from dryv.author.schema import Field, Schema

reads = dryv.Group("readenvelope")
Id = reads.property("Id", dryv.Property.string.uuid())
Text = reads.property("Text", dryv.Property.string())
Count = reads.property("Count", dryv.Property.integer())


class Database(dryv.Stores):
    main = dryv.Store("main")


@reads.schema("Record", role=dryv.SchemaRole.ENTITY)
class Record(Schema):
    id = Field(Id)
    title = Field(Text)

    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(storage=dryv.Storage("records"))


class Search(Parameters):
    title = Parameter(Text)
    limit = Parameter(Count)
    offset = Parameter(Count)


class SearchInput(Input):
    title = Field(Text)
    limit = Field(Count)
    offset = Field(Count)


Rows = reads.read(
    "Rows",
    Read(Record)
    .params(Search)
    .select(Record.id, Record.title)
    .where(lambda row, args: (row.field(Record.title).equal(args.field(Search.title)),))
    .order(lambda row: (row.field(Record.id).order(),))
    .page(limit=Search.limit, offset=Search.offset, maximum=100),
)


@reads.schema("Row", query=Rows)
class Row(Schema):
    pass


@reads.schema("Page")
class Page(Schema):
    items = Field(Row).array()
    count = Field(Count)
    size = Field(Count)
    start = Field(Count)


List = reads.operation("List", Operation(input=SearchInput, output=Page))
List.query(
    Rows,
    dryv.bind(Search.title, List.input.field(SearchInput.title)),
    dryv.bind(Search.limit, List.input.field(SearchInput.limit)),
    dryv.bind(Search.offset, List.input.field(SearchInput.offset)),
    envelope=Read.Envelope(rows=Page.items, total=Page.count, limit=Page.size, offset=Page.start),
)
app = dryv.App("readenvelope").groups(reads).stores(Database)
