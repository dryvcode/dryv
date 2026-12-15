from __future__ import annotations

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.generation.usage import ProjectSkills, SkillDeclarations

_INLINE = {
    "use": {
        "review": {"id": "dryv/contract-review", "version": "1"},
        "local": {"path": "dryv/skills/local"},
    },
    "toolsets": {"review": {"tools": [{"provider": "tracker", "name": "get", "as": "issue"}]}},
}


def test_skills_are_inline_or_in_one_file() -> None:
    assert ProjectSkills.model_validate(_INLINE).file is None
    assert ProjectSkills.model_validate({"file": "dryv/dryv.skill.yaml"}).use == {}


@pytest.mark.parametrize(
    "value",
    [
        {**_INLINE, "file": "dryv/dryv.skill.yaml"},
        {"file": "../outside.yaml"},
        {"use": {"local": {"path": "/absolute"}}},
        {"unknown": {}},
    ],
)
def test_invalid_declarations_are_refused(value: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ProjectSkills.model_validate(value)


def test_a_referenced_file_cannot_point_further() -> None:
    with pytest.raises(ValidationError):
        SkillDeclarations.model_validate({"file": "other.yaml"})
