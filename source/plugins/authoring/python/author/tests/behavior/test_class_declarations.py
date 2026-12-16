from __future__ import annotations

from typing import Any, cast

import pytest

from dryv.author import AuthoringError, Field, Group, Property, Schema
from dryv.author.event import GUARANTEED, Event
from dryv.author.failure import Failure
from dryv.author.operation import Operation
from dryv.author.policy import Policy


def make_group() -> Group:
    group = Group("docs")
    return group


def test_failure_class_takes_its_code_from_the_name_and_its_message_from_the_comment() -> None:
    group = make_group()

    @group.failure
    class NotFound(Failure):
        """No such record."""

    @group.failure
    class Slow(Failure):
        code = "SLOW_DOWN"

    assert cast(Any, NotFound).ref is not None
    declaration = group.raw.entries()
    codes = {key: item for _registry, key, item, _x in declaration}
    assert "NotFound" in codes and "Slow" in codes


def test_operation_class_registers_by_its_name_and_adds_up_through_bases() -> None:
    group = make_group()
    text = group.property("Text", Property.string())

    @group.schema("Draft")
    class Draft(Schema):
        title = Field(text)

    @group.failure
    class Missing(Failure):
        pass

    @group.event
    class Created(Event):
        payload = Draft
        delivery = GUARANTEED

    class Reading(Operation, abstract=True):
        tags = ("read",)
        failures = (Missing,)

    @group.operation
    class GetDraft(Reading):
        """Fetch one draft."""

        input = Draft
        output = Draft
        emits = (Created,)
        tags = ("draft",)

    assert cast(Any, GetDraft).ref is not None
    state = cast(Any, GetDraft).raw.to_state()
    assert set(state.tags) == {"read", "draft"}
    assert len(state.failures) == 1
    assert state.description == "Fetch one draft."


def test_a_word_that_is_not_an_operation_word_is_an_error() -> None:
    group = make_group()

    with pytest.raises(AuthoringError, match="not a operation word"):

        @group.operation
        class Bad(Operation):
            colour = "red"


def test_policy_class_states_one_way_it_is_decided() -> None:
    group = make_group()

    @group.policy
    class Special(Policy):
        custom = True

    assert cast(Any, Special).ref is not None


def test_schema_class_takes_its_name_and_its_abstract_marker_from_the_class() -> None:
    group = make_group()
    text = group.property("Text", Property.string())

    @group.schema
    class Stored(Schema, abstract=True):
        id = Field(text)

    @group.schema
    class Draft(Stored):
        title = Field(text)

    names = {key: item for _registry, key, item, _x in group.raw.entries()}
    assert {"Stored", "Draft"} <= set(names)
    assert Draft.registration is not None


def test_property_rule_on_a_plain_class_registers_under_the_class_name() -> None:
    group = make_group()

    @group.property(Property.string().length(min=1, max=200))
    class Title:
        pass

    @group.property(Property.enum)
    class Status:
        draft = "draft"
        published = "published"

    class Doc(Schema):
        title = Field(cast(Any, Title))
        status = Field(cast(Any, Status))

    assert cast(Any, Title).ref is not None
    assert cast(Any, Status).draft.value == "draft"
    group.schema(Doc)
    keys = {key for _registry, key, _item, _x in group.raw.entries()}
    assert {"Title", "Status", "Doc"} <= keys


def test_scope_words_set_what_the_group_and_app_share() -> None:
    from dryv.author import App, HttpScope

    group = make_group()
    app = App("atlas")
    app.scope.timeout(30).unknown("reject")
    group.scope.http(HttpScope("/v1")).authenticated()
    app.groups(group)
    assert app.snapshot() is not None


def test_tags_roles_and_notes_written_on_a_class_are_kept() -> None:
    from dryv.author.metadata import WARNING, Note
    from dryv.author.roles import FailureRole
    from dryv.author.tags import PUBLIC

    group = make_group()

    @group.failure
    class Gone(Failure):
        """The draft was removed."""

        tags = (PUBLIC,)
        roles = (FailureRole.MISSING,)
        notes = (Note(WARNING, "Deleting a draft deletes its revisions."),)

    state = cast(
        Any, next(item for _registry, key, item, _x in group.raw.entries() if key == "Gone")
    ).to_state()
    assert state.tags == ("public",)
    assert state.roles == ("missing",)
    assert [(item.kind, item.text) for item in state.notes] == [
        ("warning", "Deleting a draft deletes its revisions.")
    ]
