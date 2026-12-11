"""Run every conformance case against the Python Engine.

`DRYV_CONFORMANCE_UPDATE=1 uv run pytest tests/conformance` rewrites each `expected.json` from the Engine's
current answer; review the diff before committing it.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import pytest

from tests.conformance.cases import (
    CASES_ROOT,
    Expected,
    case_directories,
    dump_expected,
    external_project_path,
    read_case,
    run_case,
)

_DIRECTORIES = case_directories()


def test_there_are_conformance_cases() -> None:
    assert _DIRECTORIES, f"no case.json under {CASES_ROOT}"


def test_case_ids_match_their_folder_names() -> None:
    assert [read_case(path).id for path in _DIRECTORIES] == [path.name for path in _DIRECTORIES]


@pytest.mark.parametrize("directory", _DIRECTORIES, ids=[path.name for path in _DIRECTORIES])
def test_engine_matches_expected(directory: Path) -> None:
    case = read_case(directory)
    if case.external_project_env and external_project_path(case) is None:
        pytest.skip(
            f"set {case.external_project_env} to a folder holding project.json to run this case"
        )
    actual = asyncio.run(run_case(directory))
    expected_path = directory / "expected.json"
    if os.environ.get("DRYV_CONFORMANCE_UPDATE") == "1":
        expected_path.write_text(dump_expected(actual), encoding="utf-8")
        return
    expected = Expected.model_validate_json(expected_path.read_text(encoding="utf-8"))
    assert actual == expected
