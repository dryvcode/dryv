"""A projection keeps the optional and nullable change written on a field it takes (gap 74)."""

import pytest

from dryv.author import dryv
from dryv.author.contracts import SchemaState
from dryv.author.projection import CUSTOM


def _usage(mode: str) -> dict[str, tuple[bool | None, bool | None]]:
    group = dryv.Group("directory")
    text = group.property("Description", dryv.Property.string())

    @group.schema
    class Publisher(dryv.Schema):
        description = dryv.Field(text).nullable()

    if mode == "modify":

        @group.projection(Publisher)
        class Edit:
            purpose = CUSTOM
            pick = (Publisher.description,)
            modify = (Publisher.description.optional(),)

    elif mode == "pick":

        @group.projection(Publisher)
        class Edit:  # type: ignore[no-redef]
            purpose = CUSTOM
            pick = (Publisher.description.optional(),)

    else:

        @group.projection(Publisher)
        class Edit:  # type: ignore[no-redef]
            purpose = CUSTOM
            pick = (Publisher.description,)

    state = next(
        item.state
        for item in dryv.App("a").groups(group).snapshot().declarations
        if item.name == "Edit"
    )
    assert isinstance(state, SchemaState) and state.projection is not None
    return {k: (v.optional, v.nullable) for k, v in state.projection.usage.items()}


@pytest.mark.parametrize("mode", ["modify", "pick"])
def test_an_optional_change_reaches_the_projection(mode: str) -> None:
    assert _usage(mode) == {"description": (True, None)}


def test_an_unchanged_selection_adds_no_usage() -> None:
    assert _usage("none") == {}
