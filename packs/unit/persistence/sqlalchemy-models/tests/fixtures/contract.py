"""The contract the use-case conformance run generates against: reads of every supported kind."""
import json
from dryv.author import dryv
from dryv.author.operation import Operation
from dryv.compiler.modules.lowering import compile_ir

group = dryv.Group("drafts")
Id = group.property("Id", dryv.Property.string.uuid())
Text = group.property("Text", dryv.Property.string())
Count = group.property("Count", dryv.Property.integer())

@group.schema("Workspace", role=dryv.SchemaRole.ENTITY)
class Workspace(dryv.Schema):
    id = dryv.Field(Id)
    name = dryv.Field(Text)
    @classmethod
    def facets(cls):
        return dryv.SchemaFacets(storage=dryv.Storage("workspaces").identity(cls.id))

@group.schema("Draft", role=dryv.SchemaRole.ENTITY)
class Draft(dryv.Schema):
    id = dryv.Field(Id)
    title = dryv.Field(Text)
    status = dryv.Field(Text)
    score = dryv.Field(Count).nullable()
    workspace_id = dryv.Field(Id)
    @classmethod
    def facets(cls):
        return dryv.SchemaFacets(storage=dryv.Storage("drafts").identity(cls.id))
    @classmethod
    def relations(cls):
        return (dryv.relation(cls.workspace_id, Workspace.id),)

class Search(dryv.Parameters):
    title = dryv.Parameter(Text, optional=True)
    statuses = dryv.Parameter(Text, optional=True, array=True)
    score = dryv.Parameter(Count, optional=True)
    limit = dryv.Parameter(Count, optional=True)
    offset = dryv.Parameter(Count, optional=True)

Rows = group.read("Rows", dryv.Read(Draft).most(100).params(Search).select(Draft.id, Draft.title, Draft.score)
    .where(lambda row, args: (
        row.field(Draft.title).contains(args.field(Search.title)),
        row.field(Draft.status).compare("in", args.field(Search.statuses)),
        row.field(Draft.score).compare("greater-than-or-equal", args.field(Search.score)),
    ))
    .order(lambda row: (row.field(Draft.title).order(), row.field(Draft.id).order())))

@group.schema("Row", query=Rows)
class Row(dryv.Schema):
    pass
@group.schema("SearchQuery")
class SearchQuery(dryv.Schema):
    title = dryv.Field(Text).optional()
    statuses = dryv.Field(Text).array().optional()
    score = dryv.Field(Count).optional()
    limit = dryv.Field(Count).optional()
    offset = dryv.Field(Count).optional()
@group.schema("Page")
class Page(dryv.Schema):
    items = dryv.Field(Row).array()
    total = dryv.Field(Count)
    size = dryv.Field(Count)
    start = dryv.Field(Count)

@group.operation
class SearchDrafts(Operation):
    input = SearchQuery
    output = Page
    reads = Rows
    paging = dryv.Offset(offset=SearchQuery.offset, limit=SearchQuery.limit, items=Page.items, total=Page.total, echo_limit=Page.size, echo_offset=Page.start, default=10, most=50)  # fmt: skip

class ById(dryv.Parameters):
    id = dryv.Parameter(Id)
One = group.read("One", dryv.Read(Draft).params(ById).select(Draft.id, Draft.title, Draft.score)
    .where(lambda row, args: (row.field(Draft.id).equal(args.field(ById.id)),)).zero_or_one())
@group.schema("Found", query=One)
class Found(dryv.Schema):
    pass
@group.schema("Lookup")
class Lookup(dryv.Schema):
    id = dryv.Field(Id)
Gone = group.failure("Gone", "DRAFT_MISSING")
@group.operation
class GetDraft(Operation):
    input = Lookup
    output = Found
    reads = One
    failures = (Gone,)
    missing = Gone

Recent = group.read("Recent", dryv.Read(Draft).most(5).select(Draft.id, Draft.title)
    .order(lambda row: (row.field(Draft.title).order("desc"), row.field(Draft.id).order())))
@group.schema("Latest", query=Recent)
class Latest(dryv.Schema):
    pass
@group.schema("Nothing")
class Nothing(dryv.Schema):
    ignored = dryv.Field(Count).optional()
@group.operation
class RecentDrafts(Operation):
    input = Nothing
    output = [Latest]
    reads = Recent

Total = group.property("Total", dryv.Property.number.int64().range(min=0))
Best = group.property("Best", dryv.Property.number.double())
ByStatus = group.read("ByStatus", dryv.Read(Draft).most(100).group(Draft.status, drafts=dryv.count(value=Total), best=dryv.Max(of=Draft.score, value=Count)).order(lambda row: (row.field(Draft.status).order(),)))
@group.schema("StatusRow", query=ByStatus)
class StatusRow(dryv.Schema):
    pass
@group.operation
class StatusCounts(Operation):
    input = Nothing
    output = [StatusRow]
    reads = ByStatus
Distinct = group.read("Distinct", dryv.Read(Draft).most(100).distinct(Draft.status).order(lambda row: (row.field(Draft.status).order(),)))
@group.schema("StatusName", query=Distinct)
class StatusName(dryv.Schema):
    pass
@group.operation
class Statuses(Operation):
    input = Nothing
    output = [StatusName]
    reads = Distinct

class Flex(dryv.Parameters):
    sort = dryv.Parameter(Text, optional=True)
    q = dryv.Parameter(Text, optional=True)
    select = dryv.Parameter(Text, optional=True, array=True)
Flexible = group.read("Flexible", dryv.Read(Draft).most(100).params(Flex).select(Draft.id, Draft.title, Draft.status)
    .order(lambda row: (row.field(Draft.id).order(),))
    .dynamic(sort=(Flex.sort, (Draft.title, Draft.status)), search=(Flex.q, (Draft.title, Draft.status)), select=(Flex.select, (Draft.title, Draft.status))))
@group.schema("FlexRow", query=Flexible)
class FlexRow(dryv.Schema):
    pass
@group.schema("FlexShape")
class FlexShape(dryv.Schema):
    sort = dryv.Field(Text).optional()
    q = dryv.Field(Text).optional()
    select = dryv.Field(Text).array().optional()
@group.operation
class FlexDrafts(Operation):
    input = FlexShape
    output = [FlexRow]
    reads = Flexible

Cursor = group.property("Cursor", dryv.Property.string())
class KParams(dryv.Parameters):
    limit = dryv.Parameter(Count, optional=True)
    after = dryv.Parameter(Cursor, optional=True)
KRows = group.read("KRows", dryv.Read(Draft).most(100).params(KParams).select(Draft.id, Draft.title)
    .order(lambda row: (row.field(Draft.title).order(), row.field(Draft.id).order()))
    )
@group.schema("KRow", query=KRows)
class KRow(dryv.Schema):
    pass
@group.schema("KPaging")
class KPaging(dryv.Schema):
    limit = dryv.Field(Count).optional()
    after = dryv.Field(Cursor).optional()
@group.schema("KPage")
class KPage(dryv.Schema):
    items = dryv.Field(KRow).array()
    next = dryv.Field(Cursor).optional()
@group.operation
class KeysetDrafts(Operation):
    input = KPaging
    output = KPage
    reads = KRows
    paging = dryv.Keyset(after=KPaging.after, limit=KPaging.limit, items=KPage.items, next=KPage.next, default=2, most=50)  # fmt: skip

class Actor(dryv.Context):
    workspace = dryv.slot(Id)
SignedIn = group.policy("SignedIn", provides=Actor)
Mine = group.read("Mine", dryv.Read(Draft).most(100).select(Draft.id, Draft.title).order(lambda row: (row.field(Draft.title).order(), row.field(Draft.id).order())))
@group.schema("MineRow", query=Mine)
class MineRow(dryv.Schema):
    pass
@group.operation
class MyDrafts(Operation):
    input = Nothing
    output = [MineRow]
    reads = Mine
    policies = (SignedIn,)
    role = dryv.OperationRole.LIST
    scope = (Draft.workspace_id, SignedIn, Actor.workspace)

ir = compile_ir(dryv.App("drafts").groups(group).snapshot())
print(json.dumps(ir.model_dump(mode="json", by_alias=True, exclude_none=True)))
