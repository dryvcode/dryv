"""Typed declaration, request, scope and paging integration at the authoring boundary."""

from typing import assert_type

import pytest

from dryv.author import App, AuthoringError, Group, Project, Property, Variant
from dryv.author.context import Context, slot
from dryv.author.http import Http, Req, named
from dryv.author.operation import Operation
from dryv.author.projection import EDIT, KEY, READ, Projection
from dryv.author.read import Keyset
from dryv.author.schema import Field, Schema, SchemaRole
from dryv.author.storage import Storage


def test_projected_key_and_named_path_use_registered_source() -> None:
    catalog = Group("catalog")
    Code = catalog.property("Code", Property.string())

    @catalog.schema(role=SchemaRole.ENTITY)
    class Volume(Schema):
        book_code = Field(Code)
        title = Field(Code)
        facets = Storage("volumes", identity=(book_code,))

    @catalog.schema.projection(Volume)
    class ByCode(Schema):
        purpose = KEY

    key = Field.selected(ByCode, Volume.book_code)
    assert_type(key, Field[str])
    assert key.owner is ByCode
    assert vars(ByCode)["book_code"] is key

    @catalog.schema.projection("ByLabel", source=Volume, purpose=READ)
    class ByLabel(Schema):
        label = Field.project(Volume.book_code)

    assert_type(ByLabel.label, Field[str])
    assert Field.selected(ByLabel, Volume.book_code) is ByLabel.label
    assert ByLabel.label.owner is ByLabel
    assert Volume.book_code.owner is Volume

    @catalog.schema.projection("OptionalLabel", source=Volume, purpose=READ)
    class OptionalLabel(Schema):
        label = Field.project(Volume.book_code).nullable()

    assert_type(OptionalLabel.label, Field[str | None])
    with pytest.raises(AuthoringError, match="matching projection"):
        Field.selected(OptionalLabel, Volume.book_code)
    with pytest.raises(AuthoringError, match="matching projection"):
        Field.selected(ByCode, Volume.title)
    get = (
        catalog.operation("Get")
        .input(ByCode)
        .facets(Http.get("/{bookCode}", Req(path=named(key, "bookCode"))))
    )
    Project("library").apps(App("api").groups(catalog).provides(get)).snapshot()


def test_edit_projection_as_whole_body() -> None:
    catalog = Group("catalog")
    Flag = catalog.property("Flag", Property.boolean())
    Editor = catalog.policy("Editor", custom=True)

    @catalog.schema
    class Shelf(Schema):
        visible = Field(Flag).policy(write=Editor)

    Edit = catalog.schema.projection("Edit", Projection(Shelf).purpose(EDIT).policies(Editor))
    update = (
        catalog.operation("Update")
        .requires(Editor)
        .input(Edit)
        .facets(Http.patch("/shelf", Req(body=Edit)))
    )
    Project("library").apps(App("api").groups(catalog).provides(update)).snapshot()


def test_scope_source_on_inherited_operation() -> None:
    catalog = Group("catalog")
    Id = catalog.property("Id", Property.string())

    class Branch(Context):
        code = slot(Id)

    Access = catalog.policy("Access", provides=Branch, custom=True)

    @catalog.schema
    class Shelf(Schema):
        location = Field(Id)

    @catalog.operation
    class Restricted(Operation, abstract=True):
        policies = (Access,)

    @catalog.operation
    class Local(Restricted, abstract=True):
        tags = ("local",)

    @catalog.operation
    class Inspect(Local):
        scope = (Shelf.location, Access.field(Branch.code))

    assert Local.__dryv_abstract__


def test_keyset_accepts_union_items() -> None:
    catalog = Group("catalog")
    Code = catalog.property("Code", Property.string())

    @catalog.schema
    class Volume(Schema):
        isbn = Field(Code)

    @catalog.schema
    class Shelf(Schema):
        location = Field(Code)

    Hit = catalog.property(
        "Hit",
        Property.union(
            discriminant="kind", members=(Variant("volume", Volume), Variant("shelf", Shelf))
        ),
    )

    @catalog.schema
    class Results(Schema):
        items = Field(Hit).array()

    assert Keyset(most=50)(items=Results.items)
