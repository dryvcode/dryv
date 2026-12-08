from __future__ import annotations

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic import Projection, Schema, SchemaStorage


def test_storage_is_only_a_schema_facet() -> None:
    schema = Schema.model_validate(
        {
            "group": {"$ref": "#/groups/customers"},
            "fields": {},
            "facets": {
                "storage": {
                    "name": "customers",
                    "primary_key": ["id"],
                    "indexes": [{"fields": ["email"], "unique": True}],
                }
            },
        }
    )
    assert schema.facets is not None
    assert schema.facets.storage is not None
    assert schema.facets.storage.kind == "persistent"
    dumped = schema.model_dump(mode="json", by_alias=True, exclude_none=True)
    assert "storage" not in dumped
    assert dumped["facets"]["storage"]["name"] == "customers"


def test_old_root_schema_storage_shape_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Schema.model_validate(
            {"group": {"$ref": "#/groups/customers"}, "storage": {"primary_key": ["id"]}}
        )


def test_abstract_storage_rules_do_not_require_concrete_name() -> None:
    storage = SchemaStorage(primary_key=["id"])
    assert storage.name is None


def test_projection_is_explicit_resolved_field_map() -> None:
    projection = Projection.model_validate(
        {
            "source": {"$ref": "#/schemas/customers.Customer"},
            "purpose": "read",
            "fields": {
                "displayName": {"from": "name"},
                "email": {"from": "email", "optional": True},
            },
        }
    )
    assert projection.fields["displayName"].source_field == "name"
    assert projection.fields["email"].optional is True


def test_projection_requires_explicit_nonempty_fields() -> None:
    with pytest.raises(ValidationError):
        Projection.model_validate(
            {
                "source": {"$ref": "#/schemas/customers.Customer"},
                "purpose": "read",
                "fields": {},
            }
        )
