from __future__ import annotations

from typing import Any, cast

import pytest

from dryv.author import AuthoringError, Field, Group, Property, Schema, kind
from dryv.author.event import GUARANTEED, Event
from dryv.author.failure import Failure
from dryv.author.kind import Email
from dryv.author.metadata import Note
from dryv.author.operation import Operation
from dryv.author.policy import Policy
from dryv.author.projection import ProjectionPurpose
from dryv.author.rules import Length, Pattern, Range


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


def test_operation_class_registers_by_its_name_and_extends_its_base() -> None:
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

    @group.operation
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
    assert set(state.tags) == {"draft"}
    assert not state.failures
    assert state.extends is not None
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


def test_property_classes_keep_their_docstring_tags_roles_and_notes() -> None:
    group = make_group()

    @group.property(Property.string().tags("base"))
    class Title:
        """What a record is called."""

        tags = ("pii",)
        roles = ("title",)
        notes = (Note(Note.Kind.WARNING, "Shown to everyone."),)

    @group.property(Property.enum)
    class Status:
        """Where a draft stands."""

        tags = ("state",)
        draft = "draft"

    class Doc(Schema):
        title = Field(cast(Any, Title))
        status = Field(cast(Any, Status))

    group.schema(Doc)
    states = {
        key: cast(Any, item).to_state()
        for _registry, key, item, _x in group.raw.entries()
        if key in {"Title", "Status"}
    }
    assert states["Title"].description == "What a record is called."
    assert states["Title"].tags == ("base", "pii")
    assert states["Title"].roles == ("title",)
    assert [note.text for note in states["Title"].notes] == ["Shown to everyone."]
    assert states["Status"].description == "Where a draft stands."
    assert states["Status"].tags == ("state",)
    assert [member.value for member in cast(Any, Status)] == ["draft"]


def test_a_property_family_keeps_the_words_its_class_wrote() -> None:
    group = make_group()

    @group.property("Email")
    class Email(Property[str]):
        """A lowercase email address."""

        tags = ("pii",)
        base = Property.string().length(max=254)

    declaration = next(
        cast(Any, item) for _registry, key, item, _x in group.raw.entries() if key == "Email"
    )
    state = declaration.to_state()
    assert state.description == "A lowercase email address."
    assert state.tags == ("pii",)


def test_a_property_class_refuses_a_word_it_would_drop() -> None:
    group = make_group()

    class Title:
        tag = ("pii",)

    with pytest.raises(AuthoringError, match="remove tag"):
        group.property(Property.string())(Title)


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


def test_an_abstract_operation_is_an_ir_parent_not_a_copy() -> None:
    group = Group("bases")
    text = group.property("Text", Property.string())

    @group.schema("Item")
    class Item(Schema):
        name = Field(text)

    @group.policy
    class Member(Policy):
        custom = True

    @group.operation
    class Reading(Operation, abstract=True):
        policies = (Member,)
        tags = ("audited",)

    @group.operation
    class ReadItem(Reading):
        input = Item
        output = Item
        tags = ("mine",)

    items = {key: item for _registry, key, item, _x in group.raw.entries()}
    parent = cast(Any, items["Reading"]).to_state()
    child = cast(Any, items["ReadItem"]).to_state()
    assert parent.abstract is True and parent.extends is None
    assert parent.access.policies
    assert child.extends is not None and child.abstract is None
    assert child.tags == ("mine",)
    assert not child.access.policies


def test_a_child_must_name_a_registered_abstract_parent() -> None:
    group = Group("bases2")

    class Reading(Operation, abstract=True):
        pass

    with pytest.raises(AuthoringError, match="must be registered"):

        @group.operation
        class ReadItem(Reading):
            pass

    class Concrete(Operation):
        pass

    with pytest.raises(AuthoringError, match="not abstract"):

        @group.operation
        class Other(Concrete):
            pass


def test_a_schema_class_refuses_a_word_it_would_drop() -> None:
    group = make_group()
    text = group.property("Text", Property.string())

    class Draft(Schema):
        roles = ("entity",)
        title = Field(text)

    with pytest.raises(AuthoringError, match="does not read roles"):
        group.schema(Draft)


def test_a_projection_class_keeps_its_tags_and_notes() -> None:
    group = make_group()
    text = group.property("Text", Property.string())

    @group.schema
    class Draft(Schema):
        title = Field(text)

    @group.projection(Draft)
    class DraftView:
        """A draft as its readers see it."""

        purpose = ProjectionPurpose.READ
        tags = ("public",)
        notes = (Note(Note.Kind.ADVICE, "Cache it."),)

    state = next(
        cast(Any, item).to_state()
        for _registry, key, item, _x in group.raw.entries()
        if key == "DraftView"
    )
    assert state.tags == ("public",)
    assert [note.text for note in state.notes] == ["Cache it."]
    assert state.description.startswith("A draft as its readers see it.")


def test_a_property_class_holds_variants_derived_from_its_rule() -> None:
    group = make_group()

    integer = Property.integer()

    @group.property(integer)
    class Integer:
        """Integer bounds."""

        nonnegative = integer(range=Range(min=0))
        positive = nonnegative(range=Range(min=1))

    class Doc(Schema):
        plain = Field(cast(Any, Integer))
        count = Field(cast(Any, Integer).positive)

    group.schema(Doc)
    states = {
        key: cast(Any, item).to_state()
        for _registry, key, item, _x in group.raw.entries()
        if key.startswith("Integer")
    }
    assert set(states) == {"Integer", "Integer.nonnegative", "Integer.positive"}
    assert states["Integer"].description == "Integer bounds."
    assert states["Integer"].range is None
    assert states["Integer.nonnegative"].range.min == 0
    assert states["Integer.positive"].range.min == 1


def test_an_enum_class_lists_text_values_under_property_enum() -> None:
    group = make_group()

    @group.property(Property.enum())
    class Status:
        """Where it is."""

        pending = "pending"
        done = "done"

    class Doc(Schema):
        status = Field(Status)

    group.schema(Doc)
    assert list(cast(Any, Status).__members__) == ["pending", "done"]


def test_an_enum_class_refuses_a_value_that_is_not_text() -> None:
    group = make_group()

    class Status:
        pending = "pending"
        other = 3

    with pytest.raises(AuthoringError, match="other is not text"):
        group.property(Property.enum())(Status)


def test_keyword_options_say_what_the_chains_say() -> None:
    pairs = (
        (
            Property.string(kind=kind.Email, length=Length(max=254), description="Address."),
            Property.string.email().length(max=254).description("Address."),
        ),
        (
            Property.string(pattern=Pattern(starts=("a",))),
            Property.string().pattern(starts=("a",)),
        ),
        (Property.integer(range=Range(min=1)), Property.integer().range(min=1)),
        (
            Property.instant(precision="millisecond"),
            Property.temporal.instant().precision("millisecond"),
        ),
    )
    for keywords, chain in pairs:
        assert cast(Any, keywords.declaration).to_state() == cast(Any, chain.declaration).to_state()


def test_a_variant_takes_keyword_options_and_keeps_what_they_leave_unsaid() -> None:
    group = make_group()

    integer = Property.integer()

    @group.property(integer)
    class Integer:
        small = integer(range=Range(min=0, max=9))
        positive = small(range=Range(min=1))

    states = {key: cast(Any, item).to_state() for _registry, key, item, _x in group.raw.entries()}
    assert (states["Integer.positive"].range.min, states["Integer.positive"].range.max) == (1, 9)


def test_a_pattern_may_name_whitespace_but_not_nothing() -> None:
    spec = Property.string(pattern=Pattern(deny=("\n", "\r", " ")))
    assert cast(Any, spec.declaration).to_state().pattern.deny == ("\n", "\r", " ")
    with pytest.raises(AuthoringError, match="non-empty"):
        Property.string(pattern=Pattern(deny=("",)))


def test_a_kind_is_given_as_its_class_or_called() -> None:
    bare = cast(Any, Property.string(kind=Email).declaration).to_state()
    assert bare == cast(Any, Property.string(kind=Email()).declaration).to_state()
    assert bare.format == "email"


def test_a_class_makes_variants_by_calling_its_rule() -> None:
    group = make_group()

    text = Property.string()

    @group.property(text)
    class Text:
        argument = text(pattern=Pattern(starts=("a",)))
        command = argument(length=Length(min=1))

    states = {key: cast(Any, item).to_state() for _r, key, item, _x in group.raw.entries()}
    assert set(states) == {"Text", "Text.argument", "Text.command"}
    assert states["Text.command"].pattern.starts == ("a",)
    assert states["Text.command"].length.min == 1
    assert states["Text"].length is None


def test_a_variant_made_from_another_rule_is_refused() -> None:
    group = make_group()
    other = Property.string()

    class Text:
        short = other(length=Length(max=1))

    with pytest.raises(AuthoringError, match="not made from the class's rule"):
        group.property(Property.string())(Text)
