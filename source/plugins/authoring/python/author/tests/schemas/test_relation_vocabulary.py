"""The public relation vocabulary covers the existing canonical cardinalities."""

from dryv.author import dryv
from dryv.author.contracts import SchemaState


def test_relation_cardinality_and_lifecycle_variants_remain_authorable() -> None:
    domain = dryv.Group("relations")
    key = domain.property("Key", dryv.Property.string())

    @domain.schema("Target")
    class Target(dryv.Schema):
        id = dryv.Field(key)

    @domain.schema("Links")
    class Links(dryv.Schema):
        one = dryv.Field(key)
        many = dryv.Field(key)
        owner = dryv.Field(key).nullable()
        peers = dryv.Field(key).nullable().default(None)

        @classmethod
        def relations(cls) -> tuple[dryv.Relation, ...]:
            return (
                dryv.relation(cls.one, Target.id, cardinality="one-to-one", on_delete="restrict"),
                dryv.relation(cls.many, Target.id, cardinality="one-to-many", on_delete="cascade"),
                dryv.relation(cls.owner, Target.id, cardinality="many-to-one", on_delete="detach"),
                dryv.relation(cls.peers, Target.id, cardinality="many-to-many", on_delete="reset"),
            )

    snapshot = dryv.App("relations").groups(domain).snapshot()
    state = next(item.state for item in snapshot.declarations if item.name == "Links")
    assert isinstance(state, SchemaState)
    relations = [field.relation for field in state.fields.values()]
    assert {relation.cardinality for relation in relations if relation is not None} == {
        "one-to-one",
        "one-to-many",
        "many-to-one",
        "many-to-many",
    }
