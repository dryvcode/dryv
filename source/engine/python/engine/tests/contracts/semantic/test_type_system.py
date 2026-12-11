from __future__ import annotations

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic import (
    ArrayTypeExpression,
    CanonicalValue,
    GenericApplicationProperty,
    GenericDefinitionProperty,
    LengthConstraint,
    LiteralTypeExpression,
    ObjectTypeExpression,
    PrimitiveTypeExpression,
    RecordTypeExpression,
    ReferenceTypeExpression,
    SchemaField,
    TupleTypeExpression,
    TypeExpression,
    TypeParameterDefinition,
    TypeParameterExpression,
    UnionTypeExpression,
)
from tests.support.ownership import TEST_GROUP


def expression(value: object) -> TypeExpression:
    return TypeExpression.model_validate(value)


def test_primitive_and_nested_array_expressions_are_recursive() -> None:
    value = expression(
        {
            "kind": "array",
            "length": {"min": 1, "max": 5},
            "items": {
                "kind": "array",
                "length": {"exact": 2},
                "items": {"kind": "primitive", "name": "number"},
            },
        }
    )
    outer = value.root
    assert isinstance(outer, ArrayTypeExpression)
    assert outer.length == LengthConstraint(min=1, max=5)
    inner = outer.items.root
    assert isinstance(inner, ArrayTypeExpression)
    assert inner.length == LengthConstraint(exact=2)
    assert isinstance(inner.items.root, PrimitiveTypeExpression)


def test_length_exact_is_exclusive_with_min_and_max() -> None:
    assert LengthConstraint(exact=36).exact == 36
    assert LengthConstraint(min=1, max=5).max == 5
    with pytest.raises(ValidationError, match="exact"):
        LengthConstraint(exact=36, min=1)
    with pytest.raises(ValidationError, match="requires"):
        LengthConstraint()


@pytest.mark.parametrize("literal", ["ticket", 7, 1.5, True, None])
def test_literal_types_preserve_strict_literal_values(literal: object) -> None:
    value = expression({"kind": "literal", "value": literal})
    assert isinstance(value.root, LiteralTypeExpression)
    assert value.root.value == literal
    assert type(value.root.value) is type(literal)


def test_canonical_values_support_nested_structured_user_data() -> None:
    value = CanonicalValue.model_validate(
        {
            "enabled": True,
            "tags": ["dryv", "typed"],
            "limits": {"count": 3, "ratio": 1.5},
            "missing": None,
        }
    )
    assert isinstance(value.root, dict)
    assert isinstance(value.root["tags"].root, list)
    assert value.root["missing"].root is None


def test_optional_nullable_default_and_literal_null_are_distinct() -> None:
    field = SchemaField(
        kind="property",
        ref="#/properties/primitives/text",
        optional=True,
        nullable=True,
        default=CanonicalValue(root=None),
    )
    literal_null = TypeExpression(root=LiteralTypeExpression(value=None))
    assert field.optional is True
    assert field.nullable is True
    assert isinstance(field.default, CanonicalValue) and field.default.root is None
    assert isinstance(literal_null.root, LiteralTypeExpression)
    assert literal_null.root.value is None


def test_tuple_and_record_have_distinct_recursive_shapes() -> None:
    tuple_type = TypeExpression(
        root=TupleTypeExpression(
            items=[
                TypeExpression(root=PrimitiveTypeExpression(name="number")),
                TypeExpression(root=PrimitiveTypeExpression(name="number")),
            ]
        )
    )
    record_type = TypeExpression(
        root=RecordTypeExpression(
            keys=TypeExpression(root=PrimitiveTypeExpression(name="string")),
            values=TypeExpression(root=PrimitiveTypeExpression(name="string")),
        )
    )
    assert isinstance(tuple_type.root, TupleTypeExpression)
    assert isinstance(record_type.root, RecordTypeExpression)


def test_unknown_and_dynamic_are_direct_field_targets_only() -> None:
    with pytest.raises(ValidationError):
        expression({"kind": "unknown"})
    with pytest.raises(ValidationError):
        expression({"kind": "dynamic"})

    unknown = SchemaField(kind="unknown")
    dynamic = SchemaField(kind="dynamic")
    assert unknown.ref is None
    assert dynamic.ref is None


def test_object_expression_has_explicit_required_fields() -> None:
    value = TypeExpression(
        root=ObjectTypeExpression(
            fields={
                "id": TypeExpression(root=PrimitiveTypeExpression(name="string")),
                "label": TypeExpression(root=PrimitiveTypeExpression(name="string")),
            },
            required=["label", "id"],
        )
    )
    root = value.root
    assert isinstance(root, ObjectTypeExpression)
    assert root.required == ["id", "label"]


def test_union_expression_members_are_normalized_and_duplicates_rejected() -> None:
    string = TypeExpression(root=PrimitiveTypeExpression(name="string"))
    number = TypeExpression(root=PrimitiveTypeExpression(name="number"))
    first = TypeExpression(root=UnionTypeExpression(members=[string, number]))
    second = TypeExpression(root=UnionTypeExpression(members=[number, string]))
    assert first == second
    with pytest.raises(ValidationError, match="unique"):
        TypeExpression(root=UnionTypeExpression(members=[string, string]))


def test_integer_is_not_a_primitive_type_expression() -> None:
    with pytest.raises(ValidationError):
        expression({"kind": "primitive", "name": "integer"})


def test_generic_definition_and_application_are_explicit_properties() -> None:
    page = GenericDefinitionProperty(
        group=TEST_GROUP,
        parameters=[TypeParameterDefinition(name="T")],
        value=TypeExpression(
            root=ObjectTypeExpression(
                fields={
                    "items": TypeExpression(
                        root=ArrayTypeExpression(
                            items=TypeExpression(root=TypeParameterExpression(name="T"))
                        )
                    )
                },
                required=["items"],
            )
        ),
    )
    application = GenericApplicationProperty(
        group=TEST_GROUP,
        target="#/properties/generics/Page",
        arguments=[TypeExpression(root=ReferenceTypeExpression(ref="#/schemas/Ticket"))],
    )
    assert page.parameters[0].name == "T"
    assert application.target == "#/properties/generics/Page"


def test_generic_definition_rejects_duplicate_parameters() -> None:
    with pytest.raises(ValidationError, match="unique"):
        GenericDefinitionProperty(
            group=TEST_GROUP,
            parameters=[TypeParameterDefinition(name="T"), TypeParameterDefinition(name="T")],
            value=TypeExpression(root=TypeParameterExpression(name="T")),
        )


def test_known_contracts_reject_extra_fields() -> None:
    with pytest.raises(ValidationError):
        expression({"kind": "primitive", "name": "string", "python_type": "str"})
