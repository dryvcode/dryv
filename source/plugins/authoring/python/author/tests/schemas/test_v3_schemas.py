"""Schema authoring from the v3 guide: records, copies, selections, reusable fields, generic pages."""

from typing import Any, Generic, TypeVar

import pytest

from dryv.author import AuthoringError, dryv
from dryv.author.facets import drop, named
from dryv.author.find import CONTAINS, EQUAL
from dryv.author.projection import CREATE, CUSTOM, EDIT, FIND, READ, Projection
from dryv.author.roles import FieldRole
from dryv.author.rules import Length

Item = TypeVar("Item")


def build() -> tuple[dryv.Group, dict[str, Any]]:
    group = dryv.Group("directory")
    uuid_p = group.property("Uuid", dryv.Property.string.uuid())
    name_p = group.property("Name", dryv.Property.string(length=Length(min=1, max=100)))
    description_p = group.property("Description", dryv.Property.string(length=Length(max=500)))
    flag_p = group.property("Flag", dryv.Property.boolean())
    version_p = group.property("Version", dryv.Property.integer())
    email_p = group.property("Email", dryv.Property.string.email())

    @group.schema
    class Publisher(dryv.Schema):
        id = dryv.Field(uuid_p)
        version = dryv.Field(version_p)
        display_name = dryv.Field(name_p)
        description = dryv.Field(description_p).nullable()
        trusted = dryv.Field(flag_p).system()

    @group.schema
    class ProfileEdit(dryv.Schema):
        id = dryv.Field.project(Publisher.id)
        description = dryv.Field.project(Publisher.description).optional()
        same = dryv.Field.project(Publisher.description, optional=True)
        reset = dryv.Field.project(Publisher.description, optional=False)

    read_email = group.policy("ReadEmail", custom=True)
    edit_email = group.policy("EditEmail", custom=True)
    searchable = dryv.Field(name_p).find(filter=(EQUAL, CONTAINS), sort=True, search=True)

    @group.schema
    class Contact(dryv.Schema):
        publisher_id = dryv.Field(uuid_p).fixed()
        display_name = searchable.roles(FieldRole.TITLE, FieldRole.LISTED)
        alias = searchable.optional()
        email = dryv.Field(email_p).policy(read=read_email, write=edit_email)
        verified = dryv.Field(flag_p).system()

    return group, {
        "Publisher": Publisher,
        "ProfileEdit": ProfileEdit,
        "Contact": Contact,
        "ReadEmail": read_email,
        "EditEmail": edit_email,
        "name": name_p,
    }


def snapshot(group: dryv.Group) -> dict[str, Any]:
    return {item.name: item.state for item in dryv.App("v3").groups(group).snapshot().declarations}


def test_copies_keep_their_source_and_toggle_presence_independently() -> None:
    group, _ = build()
    fields = snapshot(group)["ProfileEdit"].fields
    description = fields["description"]
    assert description.copied_from is not None and description.copied_from.field == "description"
    assert description.optional is True and description.nullable is True
    assert fields["id"].optional is not True
    assert fields["same"] == description
    assert fields["reset"].optional is not True and fields["reset"].nullable is True


def test_the_four_presence_combinations_are_independent() -> None:
    group = dryv.Group("presence")
    text = group.property("Text", dryv.Property.string())

    @group.schema
    class Combos(dryv.Schema):
        plain = dryv.Field(text)
        optional = dryv.Field(text).optional()
        nullable = dryv.Field(text).nullable()
        maybe = dryv.Field(text).maybe()
        by_keyword = dryv.Field(text, optional=True, nullable=True)
        absent_array = dryv.Field(text).array().nullable()

    fields = snapshot(group)["Combos"].fields
    pairs = {key: (bool(item.optional), bool(item.nullable)) for key, item in fields.items()}
    assert pairs["plain"] == (False, False)
    assert pairs["optional"] == (True, False)
    assert pairs["nullable"] == (False, True)
    assert pairs["maybe"] == pairs["by_keyword"] == (True, True)
    assert fields["maybe"].copied_from is None
    assert pairs["absent_array"] == (False, True) and fields["absent_array"].array is not None


def test_a_copy_cannot_change_the_source_and_a_descriptor_binds_once() -> None:
    group, handles = build()
    with pytest.raises(AuthoringError):
        handles["ProfileEdit"].id.fixed()

    field = dryv.Field(handles["name"])
    with pytest.raises(AuthoringError):

        @group.schema
        class Twice(dryv.Schema):
            first = field
            second = field


def test_a_fixed_pick_keeps_its_order_and_ignores_new_fields() -> None:
    group, handles = build()
    Publisher = handles["Publisher"]

    @group.schema.projection(Publisher)
    class Card:
        purpose = CUSTOM
        pick = (Publisher.id, Publisher.display_name, Publisher.description, Publisher.trusted)

    selection = snapshot(group)["Card"].projection
    assert selection.pick == ("id", "display_name", "description", "trusted")
    with pytest.raises(AuthoringError):
        Projection(Publisher).purpose(CUSTOM).pick(Publisher.id, Publisher.id)
    with pytest.raises(AuthoringError):
        Projection(Publisher).purpose(CUSTOM).pick(handles["Contact"].alias)


def test_optional_inside_pick_and_modify_is_recorded_as_a_usage_change() -> None:
    group, handles = build()
    Publisher = handles["Publisher"]

    @group.schema.projection(Publisher)
    class ByPick:
        purpose = CUSTOM
        pick = (Publisher.id, Publisher.description.optional())

    @group.schema.projection(Publisher)
    class ByModify:
        purpose = CUSTOM
        pick = (Publisher.id, Publisher.description)
        modify = (Publisher.description.optional(),)

    found = snapshot(group)
    for key in ("ByPick", "ByModify"):
        selection = found[key].projection
        assert selection.pick == ("id", "description")
        assert selection.usage["description"].optional is True
        assert selection.usage["description"].nullable is None  # nullability is inherited
        assert "id" not in selection.usage


def test_growing_views_differ_from_fixed_picks() -> None:
    group, handles = build()
    Publisher = handles["Publisher"]

    @group.schema.projection(Publisher)
    class Summary:
        purpose = READ
        modify = (drop(Publisher.version), named(Publisher.display_name, "name"))

    group.schema.projection("Listing", Projection(Publisher).purpose(READ).omit(Publisher.version))
    found = snapshot(group)
    assert found["Summary"].projection.rename == {"display_name": "name"}
    assert "version" not in found["Summary"].projection.pick
    assert (
        found["Listing"].projection.omit == ("version",)
        and found["Listing"].projection.pick is None
    )
    with pytest.raises(AuthoringError):
        Projection(Publisher).purpose(READ).omit(Publisher.version).pick(Publisher.id)


def test_reusable_fields_get_distinct_owners_and_derived_selections() -> None:
    group, handles = build()
    Contact = handles["Contact"]

    @group.schema.projection(Contact)
    class Label:
        purpose = CUSTOM
        roles = (FieldRole.LISTED,)

    @group.schema.projection(Contact)
    class Filter:
        purpose = FIND

    found = snapshot(group)
    contact = found["Contact"].fields
    assert contact["display_name"].find == contact["alias"].find
    assert contact["alias"].optional is True and contact["display_name"].optional is not True
    assert contact["display_name"].roles == ("listed", "title") and contact["alias"].roles is None
    assert found["Label"].projection.pick == ("display_name",)
    assert found["Filter"].projection.pick == ("display_name", "alias")
    assert Contact.display_name.owner is Contact and Contact.alias.owner is Contact


def test_policy_purposes_choose_the_read_and_write_lists() -> None:
    group, handles = build()
    Contact = handles["Contact"]
    read, edit = handles["ReadEmail"], handles["EditEmail"]
    group.schema.projection("Public", Projection(Contact).purpose(READ))
    group.schema.projection("Staff", Projection(Contact).purpose(READ).policies(read))
    group.schema.projection("New", Projection(Contact).purpose(CREATE).policies(edit))
    group.schema.projection("Edit", Projection(Contact).purpose(EDIT).policies(edit))
    found = snapshot(group)
    assert found["Public"].projection.policies is None
    assert (
        found["Staff"].projection.purpose == "read" and len(found["Staff"].projection.policies) == 1
    )
    assert (
        found["New"].projection.purpose == "create" and found["Edit"].projection.purpose == "edit"
    )
    assert found["Staff"].projection.policies != found["New"].projection.policies


def test_a_base_with_a_cursor_and_a_collection_of_cards_extend_once() -> None:
    group, handles = build()

    @group.schema
    class Paged(dryv.Schema, abstract=True):
        next_cursor = dryv.Field(handles["name"]).optional()

    Publisher = handles["Publisher"]

    @group.schema.projection(Publisher)
    class Card:
        purpose = CUSTOM
        pick = (Publisher.id, Publisher.display_name)

    @group.schema
    class PublisherPage(Paged):
        items = dryv.Field(Card).array()

    page = snapshot(group)["PublisherPage"]
    assert list(page.fields) == ["items"]
    assert page.extends is not None and page.fields["items"].array is not None
    with pytest.raises(AuthoringError):

        @group.schema
        class Bad(Paged):
            next_cursor = dryv.Field(handles["name"])


def test_generic_pages_specialize_once_per_item_type() -> None:
    group, handles = build()

    @group.schema
    class Paged(dryv.Schema, abstract=True):
        next_cursor = dryv.Field(handles["name"]).optional()

    Publisher, Contact = handles["Publisher"], handles["Contact"]

    @group.schema
    class Page(Paged, Generic[Item]):
        """One page of items."""

        items = dryv.Field(Item).array()  # type: ignore[misc]

    first, again = Page.specialize(Publisher), Page.specialize(Publisher)
    second = Page.specialize(Contact)
    assert first is again and first is not second
    assert first.__name__ == "PublisherPage" and second.__name__ == "ContactPage"
    named_page = Page.specialize(Contact, name="DirectoryPage")
    assert named_page is Page.specialize(Contact, name="DirectoryPage")
    assert first.items.owner is first and first.items is not second.items

    found = snapshot(group)
    assert {"PublisherPage", "ContactPage", "DirectoryPage"} <= set(found)
    assert "Page" not in found
    assert list(found["PublisherPage"].fields) == ["items"]
    assert found["PublisherPage"].extends == found["ContactPage"].extends
    assert found["PublisherPage"].fields["items"].ref != found["ContactPage"].fields["items"].ref
    assert found["PublisherPage"].description == "One page of items."


def test_generic_pages_report_misuse() -> None:
    group, handles = build()

    @group.schema
    class Paged(dryv.Schema, abstract=True):
        next_cursor = dryv.Field(handles["name"]).optional()

    @group.schema
    class Page(Paged, Generic[Item]):
        items = dryv.Field(Item).array()  # type: ignore[misc]

    with pytest.raises(AuthoringError, match="takes 1 type argument"):
        Page.specialize(handles["Contact"], handles["Publisher"])
    with pytest.raises(AuthoringError, match="schemas or registered properties"):
        Page.specialize(3)
    with pytest.raises(AuthoringError, match="generic"):
        dryv.Field(Page)

    class Loose(dryv.Schema, Generic[Item]):
        items = dryv.Field(Item)  # type: ignore[misc]

    with pytest.raises(AuthoringError, match="Register Loose"):
        Loose.specialize(handles["Contact"])

    Page.specialize(handles["Publisher"])
    with pytest.raises(AuthoringError):
        Page.specialize(handles["Contact"], name="PublisherPage")
