from __future__ import annotations

import pytest

from dryv.author import AuthoringError, dryv


@pytest.mark.parametrize("value", (dryv.Property.string, dryv.Property.string()))
def test_field_rejects_unregistered_property_values(value: object) -> None:
    with pytest.raises(AuthoringError, match=r"register the property first: .*feature\.property"):
        dryv.Field(value)  # type: ignore[call-overload]


def test_field_names_the_modifier_for_unsupported_arguments() -> None:
    with pytest.raises(AuthoringError, match=r"'required' argument.*\.optional\(\)"):
        dryv.Field(dryv.Schema, required=False)  # type: ignore[call-overload]


def test_maybe_is_optional_and_nullable() -> None:
    group = dryv.Group("notes")
    text = group.property("Text", dryv.Property.string())

    class Note(dryv.Schema):
        both = dryv.Field(text).maybe()
        manual = dryv.Field(text).optional().nullable()

    both = dryv.field(text).maybe()
    manual = dryv.field(text).optional().nullable()
    assert both.spec._optional and both.spec._nullable
    assert (both.spec._optional, both.spec._nullable) == (
        manual.spec._optional,
        manual.spec._nullable,
    )
    assert Note is not None
