"""Group-owned applications retain separate provision, consumption and store access."""

from dryv.author import dryv
from dryv.author.access import AppAccess, StoreAccess

experience = dryv.Group("experience")
data = dryv.Group("data")
Id = data.property("Id", dryv.Property.string.uuid())


@data.schema("Item", role=dryv.SchemaRole.ENTITY)
class Item(dryv.Schema):
    id = dryv.Field(Id)

    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(storage=dryv.Storage("items"))


Echo = data.operation("Echo", dryv.Operation(input=Item, output=Item))
Web = experience.surface("Web", dryv.Surface("web"))


class Database(dryv.Stores):
    main = dryv.Store("main")


Api = (
    experience.application("Api")
    .groups(data)
    .stores(Database)
    .provides(Echo)
    .access(StoreAccess(read=True))
)
Reporting = (
    experience.application("Reporting")
    .groups(data)
    .stores(Database)
    .access(AppAccess(Api, operations=(Echo,)))
    .surfaces(Web)
)
Permit = data.policy("Permit", custom=True).role(dryv.PolicyRole.AUTHORIZATION)
Gateway = (
    experience.application("Gateway")
    .groups(data)
    .stores(Database)
    .access(AppAccess(Api, operations=(Echo,), relay=True, policies=[Permit]))
)
app = dryv.App("groupapps").groups(experience, data).stores(Database)
