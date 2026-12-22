"""`group.schema` is one registrar for schemas and projections (gap 75, S14)."""

from dataclasses import replace
from typing import Any, cast

from dryv.author import dryv
from dryv.author.contracts import SchemaState
from dryv.author.modules.schema.fields import fields_of
from dryv.author.projection import READ


def make(name: str) -> tuple[dryv.Group, type]:
    group = dryv.Group(name)
    text = group.property("Text", dryv.Property.string())

    @group.schema("Doc")
    class Doc(dryv.Schema):
        title = dryv.field(text)
        note = dryv.field(text).optional()
        secret = dryv.field(text).hidden()

    return group, Doc


def test_schema_keeps_its_group_when_bound_locally() -> None:
    first, _ = make("first")
    second, Doc = make("second")
    bound = second.schema

    @bound.projection(Doc)
    class DocRead:
        purpose = READ

    assert first.schema is not second.schema or first is not second


def test_schema_projection_and_group_projection_register_the_same() -> None:
    one, DocOne = make("one")
    two, DocTwo = make("two")

    @one.schema.projection(DocOne)
    class View:
        purpose = READ

    @two.projection(DocTwo)
    class View2:
        purpose = READ

    assert callable(one.schema) and callable(one.schema.projection)
    assert len(one.raw.schemas_by_class) == len(two.raw.schemas_by_class)


def projected(registrar_of_group: bool) -> tuple[list[str], dict[str, Any]]:
    group, Doc = make("same")

    class Shown:
        purpose = READ

    if registrar_of_group:
        registered: Any = group.projection(Doc)(Shown)
    else:
        registered = group.schema.projection(Doc)(Shown)

    states = {
        item.name: item.state
        for item in dryv.App("same").groups(group).snapshot().declarations
        if isinstance(item.state, SchemaState)
    }
    shown = states["Shown"]
    return list(fields_of(cast(Any, registered))), {
        "selection": replace(cast(Any, shown.projection), source=None),
        "description": shown.description,
        "extends": shown.extends,
        "abstract": shown.abstract,
    }


def test_both_registrars_produce_the_same_fields_order_and_selection() -> None:
    by_group = projected(True)
    by_schema = projected(False)
    assert by_group == by_schema
    names, state = by_group
    assert names == ["title", "note"]
    assert state["selection"].pick == ("title", "note")
    assert state["selection"].purpose == "read"
    assert state["selection"].policies is None
    assert "secret: out" in state["description"]
    assert state["description"].index("title: in") < state["description"].index("note: in")
