from __future__ import annotations

import pytest

from dryv.engine.modules.generation.context import CONTEXT_TYPE_BY_KEY, ContextFieldDefinition


def _field(type_key: str, field_name: str) -> ContextFieldDefinition:
    definition = CONTEXT_TYPE_BY_KEY[type_key]
    return next(field for field in definition.fields if field.name == field_name)


@pytest.mark.parametrize(
    "type_key",
    (
        "primitive-type",
        "reference-type",
        "literal-type",
        "array-type",
        "tuple-type",
        "record-type",
        "object-type",
        "union-type",
        "parameter-type",
        "generic-type",
        "nullable-type",
        "interval-schedule",
        "daily-schedule",
    ),
)
def test_variant_discriminator_is_required_in_registry(type_key: str) -> None:
    assert _field(type_key, "kind").required is True


def test_file_mode_is_required_in_registry() -> None:
    assert _field("file", "mode").required is True
