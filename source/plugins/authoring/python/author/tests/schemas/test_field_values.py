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
