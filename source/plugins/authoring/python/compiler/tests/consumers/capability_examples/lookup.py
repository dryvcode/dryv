"""A query-bound endpoint with explicit input, policy context and missing-result handling."""

from dryv.author import dryv
from dryv.author.access import StoreAccess

lookup = dryv.Group("readbinding")
Text = lookup.property("Text", dryv.Property.string())


class Database(dryv.Stores):
    main = dryv.Store("main")


@lookup.schema("Item", role=dryv.SchemaRole.ENTITY)
class Item(dryv.Schema):
    name = dryv.Field(Text)
    workspace = dryv.Field(Text)

    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(storage=dryv.Storage("items").identity(cls.name))


class Input(dryv.Input):
    name = dryv.Field(Text)


class Search(dryv.Parameters):
    name = dryv.Parameter(Text)
    workspace = dryv.Parameter(Text)


class Member(dryv.Context):
    workspace = dryv.slot(Text)


WorkspaceMember = lookup.policy("Member", provides=Member)
Missing = lookup.failure("Missing", "ITEM_MISSING")
ByName = lookup.read(
    "ByName",
    dryv.Read(Item)
    .params(Search)
    .where(
        lambda row, args: (
            row.field(Item.name).equal(args.field(Search.name)),
            row.field(Item.workspace).equal(args.field(Search.workspace)),
        ),
    )
    .select(Item.name, Item.workspace)
    .zero_or_one(),
)


@lookup.schema("ItemResult", query=ByName)
class ItemResult(dryv.Schema):
    # Canonical query-derived schema; dynamic selections do not invent Python members.
    pass


Get = dryv.Operation(input=Input, output=ItemResult).requires(WorkspaceMember).failures(Missing)
Get.query(
    ByName,
    dryv.bind(Search.name, Get.input.field(Input.name)),
    dryv.bind(Search.workspace, WorkspaceMember.field(Member.workspace)),
    missing=Missing,
)
lookup.feature("Reads").operation("Get", Get)
app = (
    dryv.App("readbinding")
    .groups(lookup)
    .stores(Database)
    .provides(Get)
    .access(StoreAccess(read=True))
)
