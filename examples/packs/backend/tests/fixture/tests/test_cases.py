"""The shared accept/reject cases in examples/packs/cases.json."""

import json
import os
from pathlib import Path
from typing import TypedDict

import pytest
from pydantic import BaseModel, ValidationError

from _generated.api import models


class Case(TypedDict):
    schema: str
    name: str
    input: dict[str, object]
    valid: bool


CASES: list[Case] = json.loads(Path(os.environ["DRYV_CASES"]).read_text())["cases"]


@pytest.mark.parametrize(
    "case", CASES, ids=[f"{c['schema']}: {c['name']}" for c in CASES]
)
def test_case(case: Case) -> None:
    model: type[BaseModel] = getattr(models, case["schema"])
    text = json.dumps(case["input"])
    if case["valid"]:
        value = model.model_validate_json(text)
        # What was accepted can be written out and read back.
        model.model_validate_json(value.model_dump_json())
    else:
        with pytest.raises(ValidationError):
            model.model_validate_json(text)
