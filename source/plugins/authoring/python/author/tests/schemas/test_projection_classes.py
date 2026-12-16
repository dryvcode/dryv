"""A projection written as a class derives its fields from a purpose, a pick or roles."""

from typing import Any, cast

import pytest

from dryv.author import AuthoringError, dryv
from dryv.author.facets import drop, named
from dryv.author.find import EQUAL
from dryv.author.modules.schema.fields import fields_of
from dryv.author.projection import CREATE, CUSTOM, FIND, KEY, READ
from dryv.author.roles import FieldRole
from dryv.author.schema import helpers as sh
from dryv.author.storage import Storage


def names(schema: type) -> list[str]:
    return list(fields_of(cast(Any, schema)))


def make() -> tuple[dryv.Group, Any]:
    group = dryv.Group("proj")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Draft")
    class Draft(dryv.Schema):
        id = dryv.field(text).system()
        title = dryv.field(text).roles(FieldRole.TITLE, FieldRole.LISTED)
        language = dryv.field(text).find(filter=(EQUAL,))
        secret = dryv.field(text).hidden()

        @classmethod
        def facets(cls) -> sh.Facets:
            return sh.Facets(storage=Storage().identity(cls.id))

    return group, Draft


def test_purposes_pick_the_fields_a_record_allows() -> None:
    group, Draft = make()

    @group.projection(Draft)
    class DraftCreate:
        purpose = CREATE

    @group.projection(Draft)
    class DraftRead:
        purpose = READ

    @group.projection(Draft)
    class DraftKey:
        purpose = KEY

    @group.projection(Draft)
    class DraftFind:
        purpose = FIND

    assert DraftCreate.__name__ == "DraftCreate"
    assert names(DraftCreate) == ["title", "language", "secret"]
    assert "secret" not in names(DraftRead)
    assert names(DraftKey) == ["id"]
    assert names(DraftFind) == ["language"]


def test_modify_drops_renames_and_changes_a_field() -> None:
    group, Draft = make()

    @group.projection(Draft)
    class DraftCard:
        purpose = CREATE
        modify = (
            drop(Draft.secret),
            named(Draft.title, "name"),
            Draft.language.optional(),
        )

    assert names(DraftCard) == ["name", "language"]


def test_pick_and_roles_choose_a_custom_projection() -> None:
    group, Draft = make()

    @group.projection(Draft)
    class DraftRow:
        purpose = CUSTOM
        roles = (FieldRole.LISTED,)

    @group.projection(Draft)
    class DraftLabel:
        purpose = CUSTOM
        pick = (Draft.title, Draft.language)

    assert names(DraftRow) == ["title"]
    assert names(DraftLabel) == ["title", "language"]


def test_modify_rules_are_errors() -> None:
    group, Draft = make()
    with pytest.raises(AuthoringError, match="does nothing"):

        @group.projection(Draft)
        class Same:
            purpose = CREATE
            modify = (Draft.title.optional().required(),)

    with pytest.raises(AuthoringError, match="changed twice"):

        @group.projection(Draft)
        class Twice:
            purpose = CREATE
            modify = (drop(Draft.title), Draft.title.optional())

    with pytest.raises(AuthoringError, match="not one of its fields"):

        @group.projection(Draft)
        class Outside:
            purpose = READ
            modify = (drop(Draft.secret),)

    with pytest.raises(AuthoringError, match="names its fields"):

        @group.projection(Draft)
        class Empty:
            purpose = CUSTOM


def test_a_modified_field_adds_its_metadata_to_the_source() -> None:
    group, Draft = make()

    @group.projection(Draft)
    class DraftCard:
        purpose = CREATE
        modify = (Draft.title.roles(FieldRole.SEARCHABLE).tags("search"),)

    state = fields_of(cast(Any, DraftCard))["title"].spec.to_state()
    assert state.roles == ("listed", "searchable", "title")
    assert state.tags == ("search",)
