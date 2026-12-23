from __future__ import annotations

from typing import get_args, get_origin

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.generation.context import (
    CompositeFieldContext,
    PrimitivePropertyContext,
    PropertySemanticValueContext,
    SchemaContext,
    SchemaFieldContext,
    SemanticValueContext,
    TypeContext,
    ValuePortContext,
)


def test_recursive_type_context_uses_finite_variant_root() -> None:
    schema = TypeContext.model_json_schema()

    assert "$defs" in schema
    assert "ArrayTypeContext" in schema["$defs"]
    assert "NullableTypeContext" in schema["$defs"]


def test_schema_and_composite_fields_reuse_semantic_value_context() -> None:
    assert SchemaFieldContext.model_fields["value"].annotation is SemanticValueContext
    assert CompositeFieldContext.model_fields["value"].annotation is SemanticValueContext


def test_ports_reuse_semantic_value_context() -> None:
    assert ValuePortContext.model_fields["value"].annotation is SemanticValueContext


@pytest.mark.parametrize("kind", ["unknown", "dynamic"])
def test_unknown_and_dynamic_values_have_no_nested_branch(kind: str) -> None:
    value = SemanticValueContext.model_validate({"kind": kind, "property": None, "schema": None})

    assert value.kind == kind
    assert value.property is None
    assert value.schema_ is None


def test_property_value_requires_matching_property_subtype_branch() -> None:
    primitive = PrimitivePropertyContext.model_validate(
        {
            "id": "money",
            "name": dict.fromkeys(
                (
                    "raw",
                    "local",
                    "qualified",
                    "camel",
                    "pascal",
                    "snake",
                    "kebab",
                    "constant",
                    "title",
                ),
                "money",
            ),
            "description": None,
            "tags": [],
            "roles": [],
            "notes": [],
            "group": None,
            "feature": None,
            "lifecycle": {
                "deprecated": False,
                "since": None,
                "reason": None,
                "replaced_by": None,
                "removed": False,
            },
            "examples": [],
            "type": "number",
            "kind": "decimal",
            "format": None,
            "money": None,
            "media_types": [],
            "max_bytes": None,
            "document": None,
            "constraints": dict.fromkeys(
                (
                    "length",
                    "pattern",
                    "range",
                    "multiple_of",
                    "bits",
                    "unsigned",
                    "precision",
                    "scale",
                )
            ),
        }
    )
    value = PropertySemanticValueContext(
        kind="primitive",
        primitive=primitive,
        enum=None,
        composite=None,
        literal=None,
        union=None,
        record=None,
        tuple=None,
        generic=None,
        temporal=None,
    )

    assert value.kind == "primitive"
    assert value.primitive is primitive

    with pytest.raises(ValidationError):
        PropertySemanticValueContext(
            kind="enum",
            primitive=primitive,
            enum=None,
            composite=None,
            literal=None,
            union=None,
            record=None,
            tuple=None,
            generic=None,
            temporal=None,
        )


def test_schema_backed_value_is_distinct_from_property_backed_value() -> None:
    schema = SchemaContext.model_validate(
        {
            "id": "user",
            "name": dict.fromkeys(
                (
                    "raw",
                    "local",
                    "qualified",
                    "camel",
                    "pascal",
                    "snake",
                    "kebab",
                    "constant",
                    "title",
                ),
                "user",
            ),
            "description": None,
            "tags": [],
            "roles": [],
            "notes": [],
            "group": None,
            "feature": None,
            "role": None,
            "abstract": False,
            "reuse_source": False,
            "extends": None,
            "source": None,
            "fields": [],
            "field_order": [],
            "views": [],
            "facets": {"storage": None},
            "invariants": [],
            "examples": [],
            "example": None,
            "example_sources": [],
            "soft_delete": None,
            "unknown_properties": None,
            "owners": [],
        }
    )
    value = SemanticValueContext.model_validate(
        {"kind": "schema", "property": None, "schema": schema}
    )

    assert value.kind == "schema"
    assert value.schema_ is schema
    assert value.property is None


def test_semantic_value_primary_discriminator_is_finite() -> None:
    annotation = SemanticValueContext.model_fields["kind"].annotation
    assert set(get_args(annotation)) == {"property", "schema", "unknown", "dynamic", "geometry"}
    assert get_origin(annotation) is not None
