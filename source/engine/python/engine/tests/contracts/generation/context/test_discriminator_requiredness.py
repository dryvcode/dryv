from __future__ import annotations

from typing import get_args

import pytest
from pydantic import BaseModel, ValidationError

from dryv.engine.contracts.generation.context.metadata.file import FileContext
from dryv.engine.contracts.generation.context.operation import (
    DailyScheduleContext,
    IntervalScheduleContext,
)
from dryv.engine.contracts.generation.context.types import (
    ArrayTypeContext,
    GenericTypeContext,
    LiteralTypeContext,
    NullableTypeContext,
    ObjectTypeContext,
    ParameterTypeContext,
    PrimitiveTypeContext,
    RecordTypeContext,
    ReferenceTypeContext,
    TupleTypeContext,
    UnionTypeContext,
)

TYPE_CONTEXT_VARIANTS: tuple[type[BaseModel], ...] = (
    PrimitiveTypeContext,
    ReferenceTypeContext,
    LiteralTypeContext,
    ArrayTypeContext,
    TupleTypeContext,
    RecordTypeContext,
    ObjectTypeContext,
    UnionTypeContext,
    ParameterTypeContext,
    GenericTypeContext,
    NullableTypeContext,
)

SCHEDULE_VARIANTS: tuple[type[BaseModel], ...] = (
    IntervalScheduleContext,
    DailyScheduleContext,
)


def _assert_missing_field(error: ValidationError, field_name: str) -> None:
    assert any(
        item["loc"] == (field_name,) and item["type"] == "missing" for item in error.errors()
    )


@pytest.mark.parametrize("model", TYPE_CONTEXT_VARIANTS)
def test_type_context_variant_kind_is_required(model: type[BaseModel]) -> None:
    assert model.model_fields["kind"].is_required()

    with pytest.raises(ValidationError) as exc_info:
        model.model_validate({})

    _assert_missing_field(exc_info.value, "kind")


def test_array_type_rejects_value_without_kind() -> None:
    with pytest.raises(ValidationError) as exc_info:
        ArrayTypeContext.model_validate(
            {
                "items": {"kind": "primitive", "name": "string"},
                "length": None,
            }
        )

    _assert_missing_field(exc_info.value, "kind")


@pytest.mark.parametrize("model", SCHEDULE_VARIANTS)
def test_schedule_variant_kind_is_required(model: type[BaseModel]) -> None:
    assert model.model_fields["kind"].is_required()

    with pytest.raises(ValidationError) as exc_info:
        model.model_validate({})

    _assert_missing_field(exc_info.value, "kind")


def test_file_mode_is_required_and_rendered_only() -> None:
    mode_field = FileContext.model_fields["mode"]

    assert mode_field.is_required()
    assert get_args(mode_field.annotation) == ("rendered",)

    with pytest.raises(ValidationError) as missing_mode:
        FileContext.model_validate({})

    _assert_missing_field(missing_mode.value, "mode")

    with pytest.raises(ValidationError) as invalid_mode:
        FileContext.model_validate({"mode": "raw"})

    assert any(
        item["loc"] == ("mode",) and item["type"] == "literal_error"
        for item in invalid_mode.value.errors()
    )
