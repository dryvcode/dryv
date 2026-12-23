"""A paged observation log with a related instrument."""

from dryv.author import dryv
from dryv.author.access import StoreAccess
from dryv.author.http import RestOf
from dryv.author.mutation import Mutation, assign, from_input
from dryv.author.transaction import Result, Transaction, result


class Database(dryv.Stores):
    main = dryv.Store("main")


log = dryv.Group("log")
log.scope.storage(dryv.StorageScope(store=Database.main, namespace="log"))
Id = log.property("Id", dryv.Property.string.uuid())
Text = log.property("Text", dryv.Property.string())
Count = log.property("Count", dryv.Property.integer())
Moment = log.property(
    "Moment", dryv.Property.temporal.instant().precision("millisecond")
)
Tick = log.property("Tick", dryv.Property.temporal.instant().precision("microsecond"))
Day = log.property("Day", dryv.Property.temporal.date())


@log.schema("Instrument", role=dryv.SchemaRole.ENTITY)
class Instrument(dryv.Schema):
    id = dryv.Field(Id)
    calibrated = dryv.Field(Moment)
    installed = dryv.Field(Day)
    tick = dryv.Field(Tick)

    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(storage=dryv.Storage("instruments").identity(cls.id))


@log.schema("Observation", role=dryv.SchemaRole.ENTITY)
class Observation(dryv.Schema):
    id = dryv.Field(Id)
    instrument = dryv.Field(Id)
    observed = dryv.Field(Moment)
    reviewed = dryv.Field(Moment).nullable()
    note = dryv.Field(Text)

    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(storage=dryv.Storage("observations").identity(cls.id))

    @classmethod
    def relations(cls) -> tuple[dryv.Relation, ...]:
        return (dryv.relation(cls.instrument, Instrument.id),)


@dryv.shape(source=Instrument)
class InstrumentShape(dryv.Shape):
    checked = dryv.column(Instrument.calibrated)
    installed = dryv.column(Instrument.installed)
    tick = dryv.column(Instrument.tick)


@dryv.shape(source=Observation)
class EntryShape(dryv.Shape):
    id = dryv.column(Observation.id)
    moment = dryv.column(Observation.observed)
    reviewed = dryv.column(Observation.reviewed)
    note = dryv.column(Observation.note)
    instrument = dryv.related(Observation.instrument, InstrumentShape)


class Params(dryv.Parameters):
    limit = dryv.Parameter(Count, optional=True)
    after = dryv.Parameter(Text, optional=True)
    at = dryv.Parameter(Moment, optional=True, absent="skip")


entries = log.read(
    "Entries",
    dryv.Read(Observation)
    .params(Params)
    .select(EntryShape)
    .where(
        lambda row, args: (
            row.field(Observation.observed).equal(args.field(Params.at)),
        )
    )
    .order(
        lambda row: (
            row.field(Observation.observed).order("desc"),
            row.field(Observation.id).order(),
        )
    )
    .keyset(limit=Params.limit, after=Params.after, maximum=100, default=50),
)


@log.schema("InstrumentView", query=entries, selection=(EntryShape.instrument,))
class InstrumentView(dryv.Schema):
    pass


@log.schema("Entry", query=entries)
class Entry(dryv.Schema):
    pass


@log.schema("Page")
class Page(dryv.Schema):
    items = dryv.Field(Entry).array()
    next = dryv.Field(Text).optional()


@log.schema("Filter")
class Filter(dryv.Schema):
    limit = dryv.Field(Count).optional()
    after = dryv.Field(Text).optional()
    at = dryv.Field(Moment).optional()


read = (
    dryv.Operation(input=Filter, output=Page)
    .role(dryv.OperationRole.LIST)
    .cache(ttl=300, shared=True)
)
read.query(
    entries,
    dryv.bind(Params.limit, read.input.field(Filter.limit)),
    dryv.bind(Params.after, read.input.field(Filter.after)),
    dryv.bind(Params.at, read.input.field(Filter.at)),
    envelope=dryv.Read.Envelope(rows=Page.items, next=Page.next),
)
read.facets(
    dryv.OperationFacets(
        http=dryv.http.get("/entries").input(
            query=[Filter.limit, Filter.after, Filter.at]
        )
    )
)
history = log.feature("History")
endpoint = history.operation("ListEntries", read)


@log.schema.projection(
    "Annotation", source=Observation, purpose=dryv.ProjectionPurpose.EDIT
)
class Annotation(dryv.Schema):
    id = dryv.Field.project(Observation.id)
    note = dryv.Field.project(Observation.note)


@log.schema.projection(Observation)
class Recorded(dryv.Schema):
    purpose = dryv.ProjectionPurpose.READ


missing = log.failure("Missing", "OBSERVATION_MISSING")
annotate = history.operation(
    "Annotate",
    dryv.Operation(input=Annotation, output=Recorded)
    .role(dryv.OperationRole.UPDATE)
    .failures(missing),
)
annotate.mutation(
    Mutation.update(Observation)
    .select(assign(Observation.id, from_input(annotate.input.field(Annotation.id))))
    .set(assign(Observation.note, from_input(annotate.input.field(Annotation.note))))
    .missing(missing)
    .returning(Recorded)
)
annotate.facets(
    dryv.OperationFacets(
        http=dryv.http.post("/annotations")
        .req(body=RestOf(Annotation))
        .res(200)
        .failure(missing, status=404)
    )
)


def apply_note(tx: Transaction[Annotation]) -> Result[Recorded]:
    updated = tx.call("updated", annotate, tx.input)
    return result(Recorded, updated)


batch = log.transaction(
    "Apply", input=Annotation, output=Recorded, steps=apply_note, store=Database.main
)
atomic = history.operation(
    "ApplyNote",
    dryv.Operation(input=Annotation, output=Recorded)
    .query(batch)
    .failures(missing)
    .facets(
        dryv.OperationFacets(
            http=dryv.http.post("/apply")
            .req(body=RestOf(Annotation))
            .res(200)
            .failure(missing, status=404)
        )
    ),
)
app = (
    dryv.App("observations")
    .groups(log)
    .stores(Database)
    .provides(endpoint, annotate, atomic)
    .access(StoreAccess(read=True, write=True))
)
