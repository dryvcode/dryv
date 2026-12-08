from __future__ import annotations

from typing import get_args, get_origin

from dryv.engine.contracts.generation.context import (
    CompositeFieldContext,
    EnumPropertyContext,
    EnumValueContext,
    PrimitiveConstraintsContext,
    SemanticValueContext,
    TupleItemContext,
    TuplePropertyContext,
)


def test_primitive_string_constraints_are_structured() -> None:
    fields = PrimitiveConstraintsContext.model_fields

    assert "length" in fields
    assert "pattern" in fields


def test_primitive_integer_constraints_are_structured() -> None:
    fields = PrimitiveConstraintsContext.model_fields

    assert "bits" in fields
    assert "unsigned" in fields
    assert "range" in fields
    assert "multiple_of" in fields
    assert fields["multiple_of"].alias is None


def test_primitive_decimal_precision_and_scale_are_structured() -> None:
    fields = PrimitiveConstraintsContext.model_fields

    assert "precision" in fields
    assert "scale" in fields


def test_enum_values_are_an_explicit_array_contract() -> None:
    annotation = EnumPropertyContext.model_fields["values"].annotation

    assert get_origin(annotation) is list
    assert get_args(annotation) == (EnumValueContext,)


def test_composite_field_reuses_semantic_value_contract() -> None:
    assert CompositeFieldContext.model_fields["value"].annotation is SemanticValueContext


def test_tuple_items_are_ordered_explicit_items() -> None:
    annotation = TuplePropertyContext.model_fields["items"].annotation

    assert get_origin(annotation) is list
    assert get_args(annotation) == (TupleItemContext,)
