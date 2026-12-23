"""Storage hooks, constraints, partition layouts and explicit placement overrides."""

from dryv.author import dryv
from dryv.author.partition import Bound, Partition, Partitioning, Series
from dryv.author.schema import Field, Relation, Schema, relation
from dryv.author.schema import helpers as sh
from dryv.author.storage import Change, Storage, bind

records = dryv.Group("storagevariants")
records.scope.storage(dryv.StorageScope(namespace="records"))
audit = dryv.Group("storageaudit").parent(records)
Text = records.property("Text", dryv.Property.string())
Count = records.property("Count", dryv.Property.integer())
Instant = records.property("Instant", dryv.Property.temporal.instant().precision("millisecond"))
Included = records.expression("Included", dryv.expression.value(True))


class Database(dryv.Stores):
    main = dryv.Store(
        "main",
        description="Record data",
        extensions=("pg_trgm",),
        namespace_descriptions={"records": "Business records"},
        execution_namespace="execution",
    )
    audit = dryv.Store("audit", description="Audit history")


audit.scope.storage(dryv.StorageScope(store=Database.audit))


@records.schema("Notice")
class Notice(Schema):
    id = Field(Text)
    change = Field(Text)


Notify = records.operation(
    "Notify",
    dryv.Operation(input=Notice).effects(writes=True, transaction=dryv.Participation.PARTICIPANT),
)


@records.schema("Node", role=dryv.SchemaRole.ENTITY)
class Node(Schema):
    id = Field(Text)
    tenant = Field(Text)
    parent = Field(Text).nullable()
    start = Field(Instant)
    end = Field(Instant)

    @classmethod
    def relations(cls) -> tuple[Relation, ...]:
        return (relation(cls.parent, cls.id),)

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(
            storage=Storage("nodes")
            .identity(cls.id)
            .unique(cls.id, cls.tenant)
            .index(cls.tenant, where=Included, description="Included tenants")
            .index(cls.start, method="brin")
            .index(cls.start, method="gist")
            .index(cls.id)
            .using("hash")
            .same("ParentTenant", through=cls.parent, match=(cls.tenant,))
            .acyclic("Tree", field=cls.parent)
            .references("ParentTuple", fields=(cls.parent, cls.tenant), target=(cls.id, cls.tenant))
            .references("ParentRelation", through=cls.parent, match=(cls.tenant, cls.tenant))
            .describe("ParentRelation", "A parent in the same tenant")
            .no_overlap(
                "Reservations",
                start=cls.start,
                end=cls.end,
                scope=(cls.tenant,),
                where=Included,
                description="Non-overlapping tenant reservations",
            )
            .hook(
                "Inserted",
                Notify,
                bind(Notify.input.field(Notice.id), Change.current(cls.id)),
                bind(Notify.input.field(Notice.change), Change.id()),
                event="insert",
                timing="after-commit",
                coverage="managed-writes",
            )
            .hook(
                "Updated",
                Notify,
                bind(Notify.input.field(Notice.id), Change.previous(cls.id)),
                bind(Notify.input.field(Notice.change), Change.id()),
                event="update",
                timing="before",
                coverage="all-writes",
            )
            .hook(
                "Deleted",
                Notify,
                bind(Notify.input.field(Notice.id), Change.previous(cls.id)),
                bind(Notify.input.field(Notice.change), Change.id()),
                event="delete",
                timing="after",
                coverage="managed-writes",
            )
        )


@records.schema("Regional", role=dryv.SchemaRole.ENTITY)
class Regional(Schema):
    id = Field(Count)
    region = Field(Text)

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(
            storage=Storage("regional")
            .identity(cls.region, cls.id)
            .partitioning(
                Partitioning(
                    strategy="list",
                    keys=(cls.region,),
                    partitions=(
                        Partition(
                            "east",
                            Bound.list("east"),
                            partitioning=Partitioning(
                                strategy="hash",
                                keys=(cls.id,),
                                partitions=(
                                    Partition("even", Bound.hash(2, 0)),
                                    Partition("odd", Bound.hash(2, 1)),
                                ),
                            ),
                        ),
                        Partition("other", Bound.default()),
                    ),
                )
            )
        )


@records.schema("NumberRange", role=dryv.SchemaRole.ENTITY)
class NumberRange(Schema):
    id = Field(Count)

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(
            storage=Storage("number_ranges").partitioning(
                Partitioning(
                    strategy="range",
                    keys=(cls.id,),
                    partitions=(
                        Partition("low", Bound.range(upper=(100,))),
                        Partition("high", Bound.range(lower=(100,))),
                    ),
                )
            )
        )


@records.schema("Daily", role=dryv.SchemaRole.ENTITY)
class Daily(Schema):
    id = Field(Count)
    at = Field(Instant)

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(
            storage=Storage("daily")
            .identity(cls.id, cls.at)
            .partitioning(
                Partitioning(
                    strategy="range",
                    keys=(cls.at,),
                    series=Series("2026-01-01", "2026-02-01", "day", "day_{year}_{month}_{day}"),
                )
            )
        )


@records.schema("Timestamped", abstract=True)
class Timestamped(Schema):
    at = Field(Instant)


@records.schema("Monthly", role=dryv.SchemaRole.ENTITY)
class Monthly(Timestamped):
    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(
            storage=Storage("monthly").partitioning(
                Partitioning(
                    strategy="range",
                    keys=(cls.at,),
                    series=Series(
                        "2026-01-01", "2027-01-01", "month", "month_{year}_{month}", step=2
                    ),
                )
            )
        )


@records.schema("Yearly", role=dryv.SchemaRole.ENTITY)
class Yearly(Timestamped):
    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(
            storage=Storage("yearly").partitioning(
                Partitioning(
                    strategy="range",
                    keys=(cls.at,),
                    series=Series("2026-01-01", "2029-01-01", "year", "year_{year}"),
                )
            )
        )


@audit.schema("AuditEntry", role=dryv.SchemaRole.ENTITY)
class AuditEntry(Schema):
    id = Field(Text)

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(storage=Storage("audit_entries"))


@audit.schema("Session", role=dryv.SchemaRole.ENTITY)
class Session(Schema):
    id = Field(Text)

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(storage=Storage("sessions", store=Database.main).kind("volatile"))


app = dryv.App("storagevariants").groups(records, audit).stores(Database, default=Database.main)
