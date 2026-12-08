from __future__ import annotations

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic import FieldQuery, SchemaField


def test_common_schema_field_usage_is_flat_and_defaults_are_omitted() -> None:
    field = SchemaField(kind="property", ref="#/properties/primitives/users.Email")
    assert field.model_dump(mode="json", by_alias=True, exclude_none=True) == {
        "kind": "property",
        "$ref": "#/properties/primitives/users.Email",
    }


def test_optional_nullable_and_array_are_explicit_exceptions() -> None:
    field = SchemaField.model_validate(
        {
            "kind": "property",
            "$ref": "#/properties/primitives/users.Email",
            "optional": True,
            "nullable": True,
            "array": {"min": 1, "max": 10},
        }
    )
    assert field.optional is True
    assert field.nullable is True
    assert field.array is not None and field.array.min == 1 and field.array.max == 10


def test_old_usage_wrapper_is_not_canonical() -> None:
    with pytest.raises(ValidationError):
        SchemaField.model_validate(
            {
                "kind": "property",
                "$ref": "#/properties/primitives/users.Email",
                "usage": {"presence": "optional"},
            }
        )


def test_query_contains_only_resolved_enabled_capabilities() -> None:
    query = FieldQuery(filter=["contains", "equal"], sort=True)
    assert query.model_dump(mode="json", exclude_none=True) == {
        "filter": ["contains", "equal"],
        "sort": True,
    }

    with pytest.raises(ValidationError):
        FieldQuery()
