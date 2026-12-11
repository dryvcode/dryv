"""The Engine checks normalization contracts; consumers own value transformation."""

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic.definitions.properties import (
    StringNormalization,
    StringProperty,
)
from dryv.engine.contracts.semantic.foundation.refs import GroupRef


def test_text_normalization_is_optional_and_does_not_transform_examples() -> None:
    group = GroupRef(ref="#/groups/shared")
    plain = StringProperty(group=group, kind="text")
    assert plain.normalization is None
    declared = StringProperty.model_validate(
        {
            "group": {"$ref": "#/groups/shared"},
            "kind": "text",
            "normalization": {"trim": True},
            "examples": ["  preserved declaration  "],
        }
    )
    assert declared.normalization == StringNormalization(trim=True)
    assert declared.examples[0].root == "  preserved declaration  "


@pytest.mark.parametrize(
    "normalization", [{}, {"trim": False}, {"trim": 1}, {"lower": True}, {"trim": "true"}]
)
def test_invalid_normalization_shapes_fail(normalization: object) -> None:
    with pytest.raises(ValidationError):
        StringProperty.model_validate(
            {
                "group": {"$ref": "#/groups/shared"},
                "kind": "text",
                "normalization": normalization,
            }
        )


def test_formats_cannot_request_text_normalization() -> None:
    with pytest.raises(ValidationError, match="text string property"):
        StringProperty(
            group=GroupRef(ref="#/groups/shared"),
            kind="format",
            format="email",
            normalization=StringNormalization(trim=True),
        )
