"""Composition owns registration and wiring, not executable behavior or inferred access."""

from dryv.author import dryv
from dryv.author.access import AppAccess, StoreAccess
from dryv.author.app import App, Facets, Project
from dryv.author.group import Group
from dryv.author.group import helpers as gh
from dryv.author.http import Scope
from dryv.author.schema.purpose import READ


class Database(dryv.Stores):
    main = dryv.Store("main", execution_namespace="jobs")


parent = (
    Group("compositionmatrix")
    .description("Shared contracts")
    .tags("domain")
    .notes(dryv.Note.Kind.NOTE, "Composition preserves authored ownership")
)
child = Group("compositionmatrix.child").parent(parent)
child.scope.http(Scope("/records"))
child.scope.storage(gh.Storage(namespace="records"))
feature = (
    child.feature("Records")
    .description("Record contracts")
    .tags("records")
    .notes(dryv.Note.Kind.NOTE, "Feature ownership does not supply implementations")
)
Text = feature.property("Text", dryv.Property.string())


@feature.schema("Record", role=dryv.SchemaRole.ENTITY)
class Record(dryv.Schema):
    title = dryv.Field(Text)

    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(storage=dryv.Storage("records"))


@feature.projection("RecordView", source=Record, purpose=READ)
class RecordView(dryv.Schema):
    title = dryv.Field.project(Record.title)


Allowed = feature.expression("Allowed", dryv.expression.value(True))
Number = feature.computation("Number", dryv.expression.value(1))
Member = feature.policy("Member", rule=Allowed)
Denied = feature.failure("Denied", "DENIED")
Changed = feature.event("Changed", dryv.Event(payload=Record).delivery(dryv.GUARANTEED))
Lookup = feature.read("Lookup", dryv.read(Record).most(100).select(Record.title))


@feature.schema("RecordItem", query=Lookup)
class RecordItem(dryv.Schema):
    """The read's result; its fields come from the query."""


Get = feature.operation("Get", dryv.Operation(output=RecordItem, array=True).query(Lookup))
Change = feature.operation(
    "Change", dryv.Operation(input=Record, output=Record).requires(Member).emits(Changed)
)
View = feature.view("View", dryv.View().part("record", dryv.Present(Get.output)))


def echo(tx: dryv.Transaction[Record]) -> dryv.Result[Record]:
    tx.require(Allowed, Denied)
    return dryv.result(Record, tx.input)


Identity = feature.transaction("Identity", input=Record, output=Record, steps=echo, read_only=True)
Workflow = dryv.Workflow()
change = dryv.Call(feature.operation("Refresh", dryv.Operation()))
Workflow.step("refresh", change).start(change)
feature.workflow("Refresh", Workflow)

# These applications compose the same registered handles; they do not copy declarations.
api = (
    App("composition_api")
    .description("Public contracts")
    .tags("api")
    .notes(dryv.Note.Kind.NOTE, "Provision is an implementation promise")
    .groups(parent, child)
    .stores(Database)
    .provides(Get, Change)
    .policies(Member)
    .facets(Facets(http=Scope("/api")))
    .access(StoreAccess(read=True, write=True))
    .execution(None, Workflow)
)
web = App("composition_web").groups(parent, child).access(AppAccess(api, operations=(Get, Change)))
inline = web.group("compositionmatrix.web")
inline.property("Label", dryv.Property.string())
project = (
    Project("compositionmatrix")
    .info(title="Composition contracts", version="0.2.0", description="Explicit wiring")
    .stores(Database)
    .apps(api, web)
)
