"""Schema class words: owner, soft_delete, unknown, tags, notes and rules()."""

from typing import Any

import pytest
from dryv.author import Note, dryv
from dryv.author.contracts.diagnostics import AuthoringError
from dryv.author.unknown import KEEP, REJECT
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def _group() -> tuple[dryv.Group, Any, Any, tuple[Any, Any, Any]]:
    g = dryv.Group("words")
    Id = g.property("Id", dryv.Property.string.uuid())
    Text = g.property("Text", dryv.Property.string())
    Instant = g.property("Instant", dryv.Property.temporal.instant().precision("millisecond"))

    class Actor(dryv.Context):
        tenant = dryv.slot(Id)

    member = g.policy("Member", provides=Actor)
    return g, Id, Text, (Instant, Actor, member)


def test_class_words_lower_like_the_facets_they_replace() -> None:
    g, Id, Text, (Instant, Actor, member) = _group()
    taken = g.failure("Taken", "TAKEN")

    @g.schema("Record")
    class Record(dryv.Schema):
        tags = ("content",)
        notes = (Note(Note.Kind.ADVICE, "Deleting hides it."),)
        id = dryv.Field(Id).system()
        tenant = dryv.Field(Id).fixed()
        title = dryv.Field(Text)
        archived_at = dryv.Field(Instant).system().maybe()

        owner = dryv.Owner(tenant, member.field(Actor.tenant))
        soft_delete = archived_at
        unknown = KEEP

        @classmethod
        def rules(cls) -> tuple[dryv.Unique, ...]:
            return (dryv.Unique(cls.tenant, cls.title, failure=taken),)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("records").identity(cls.id))

    ir = compile_ir(dryv.App("words").groups(g).snapshot())
    schema = ir.schemas["words.Record"]
    assert [item.field for item in schema.owner or []] == ["tenant"]
    assert schema.soft_delete == "archived_at"
    assert schema.unknown_properties == "keep"
    assert [item.fields for item in schema.unique or []] == [["tenant", "title"]]
    assert schema.tags == ["content"]
    assert set(schema.fields) == {"id", "tenant", "title", "archived_at"}
    assert [item.code for item in validate_runtime_ir(ir).diagnostics] == []


def test_a_class_word_and_facets_do_not_both_say_it() -> None:
    g, Id, _, _ = _group()

    with pytest.raises(AuthoringError, match="write it once"):

        @g.schema("Twice")
        class Twice(dryv.Schema):
            id = dryv.Field(Id)
            unknown = REJECT

            @classmethod
            def facets(cls) -> dryv.SchemaFacets:
                return dryv.SchemaFacets(unknown_properties="keep")

        compile_ir(dryv.App("words").groups(g).snapshot())


def test_an_owner_field_takes_the_policy_slot_named_like_it() -> None:
    g, Id, Text, (_, Actor, member) = _group()

    @g.schema("Record")
    class Record(dryv.Schema):
        id = dryv.Field(Id).system()
        tenant = dryv.Field(Id).fixed()
        title = dryv.Field(Text)

        owner = tenant

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("records").identity(cls.id))

    ir = compile_ir(dryv.App("words").groups(g).snapshot())
    entry = ir.schemas["words.Record"].owner[0]  # type: ignore[index]
    assert entry.field == "tenant"
    assert entry.policy is not None and entry.policy.ref == "#/policies/words.Member"
    assert entry.name == "tenant"
    assert member is not None and Actor is not None


def test_an_owner_field_with_no_matching_policy_slot_is_an_error() -> None:
    g, Id, _, _ = _group()

    @g.schema("Lonely")
    class Lonely(dryv.Schema):
        id = dryv.Field(Id).system()
        region = dryv.Field(Id).fixed()
        owner = region

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("lonely").identity(cls.id))

    with pytest.raises(AuthoringError, match="no policy slot"):
        compile_ir(dryv.App("words").groups(g).snapshot())
