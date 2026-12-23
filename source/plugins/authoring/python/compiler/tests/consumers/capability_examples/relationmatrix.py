"""Database lifecycle actions and independently resolved application references."""

from dryv.author import dryv
from dryv.author.access import StoreAccess
from dryv.author.schema import Field, Relation, Resolver, Schema, relation

domain = dryv.Group("relationmatrix")
Key = domain.property("Key", dryv.Property.string.uuid())


class Database(dryv.Stores):
    main = dryv.Store("main")


@domain.schema("Target", role=dryv.SchemaRole.ENTITY)
class Target(Schema):
    id = Field(Key)

    facets = dryv.Storage("targets", identity=(id,))


class Lookup(dryv.Input):
    id = Field(Key)


resolve = domain.operation("Resolve", dryv.Operation(input=Lookup, output=Target))
app = (
    dryv.App("relationmatrix")
    .groups(domain)
    .stores(Database)
    .provides(resolve)
    .access(StoreAccess(read=True))
)


@domain.schema("Links", role=dryv.SchemaRole.ENTITY)
class Links(Schema):
    one = Field(Key)
    external = Field(Key)
    facets = dryv.Storage("links", identity=(one,))
    many = Field(Key)
    owner = Field(Key).nullable()
    peers = Field(Key).nullable().default(None)

    @classmethod
    def relations(cls) -> tuple[Relation, ...]:
        return (
            relation(
                cls.external, Target.id, enforcement="reference", resolver=Resolver(app, resolve)
            ),
            relation(
                cls.one,
                Target.id,
                cardinality="one-to-one",
                enforcement="foreign-key",
                on_delete="restrict",
                on_update="restrict",
                description="One target",
            ),
            relation(
                cls.many,
                Target.id,
                cardinality="one-to-many",
                enforcement="foreign-key",
                on_delete="cascade",
                on_update="cascade",
            ),
            relation(
                cls.owner,
                Target.id,
                cardinality="many-to-one",
                enforcement="foreign-key",
                on_delete="detach",
                on_update="detach",
            ),
            relation(
                cls.peers,
                Target.id,
                cardinality="many-to-many",
                enforcement="foreign-key",
                on_delete="reset",
                on_update="reset",
            ),
        )
