"""All canonical relationship choices, independent of physical storage constraints."""

from dryv.author import dryv
from dryv.author.schema import Field, Relation, Schema, relation

domain = dryv.Group("relationmatrix")
Key = domain.property("Key", dryv.Property.string.uuid())


@domain.schema("Target")
class Target(Schema):
    id = Field(Key)


@domain.schema("Links")
class Links(Schema):
    one = Field(Key)
    many = Field(Key)
    owner = Field(Key).nullable()
    peers = Field(Key).nullable().default(None)

    @classmethod
    def relations(cls) -> tuple[Relation, ...]:
        return (
            relation(
                cls.one,
                Target.id,
                cardinality="one-to-one",
                enforcement="reference",
                on_delete="restrict",
                on_update="restrict",
                description="One target",
            ),
            relation(
                cls.many,
                Target.id,
                cardinality="one-to-many",
                enforcement="reference",
                on_delete="cascade",
                on_update="cascade",
            ),
            relation(
                cls.owner,
                Target.id,
                cardinality="many-to-one",
                enforcement="reference",
                on_delete="detach",
                on_update="detach",
            ),
            relation(
                cls.peers,
                Target.id,
                cardinality="many-to-many",
                enforcement="reference",
                on_delete="reset",
                on_update="reset",
            ),
        )


app = dryv.App("relationmatrix").groups(domain)
