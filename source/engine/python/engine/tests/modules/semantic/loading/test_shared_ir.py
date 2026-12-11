"""A Runtime IR shared between callers must come out of a whole run exactly as it went in.

The loader hands every caller of one workspace text the same frozen `DryvIR`. Frozen models still hold lists
and dicts, so this runs every conformance case with sharing forced on (the size threshold is dropped) and
checks that each shared IR equals a fresh parse of its text afterwards: nothing in validation or planning may
edit it in place.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from dryv.engine.contracts.engine import GenerateRequest, PlanRequest, ValidateRequest
from dryv.engine.modules.semantic.loading import loader
from dryv.engine.modules.semantic.loading.parsing import parse_text
from dryv.engine.runtime import create_engine
from tests.conformance.cases import build_project, case_directories, read_case

_DIRECTORIES = case_directories()


@pytest.mark.parametrize("directory", _DIRECTORIES, ids=[path.name for path in _DIRECTORIES])
def test_shared_ir_is_not_edited_by_validation_or_planning(
    directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(loader, "_PAYLOAD_CACHE_MIN_CHARS", 0)
    monkeypatch.setattr(loader, "_payload_cache", [])
    monkeypatch.setattr(loader, "_ir_cache", [])
    case = read_case(directory)
    if case.external_project_env:
        pytest.skip("external case")
    project = build_project(directory, case)

    async def run() -> None:
        engine = create_engine()
        await engine.validate(ValidateRequest(request_id="shared:validate", project=project))
        await engine.plan(PlanRequest(request_id="shared:plan", project=project))

    asyncio.run(run())

    for text, document_format, shared in list(loader._ir_cache):
        fresh = loader.parse(parse_text(text, document_format))
        assert shared == fresh


def test_one_generation_validates_a_shared_ir_less_often(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.integration.test_runtime_engine import _FakeRenderer, _project

    def counted(name: str) -> int:
        monkeypatch.setattr(loader, "_payload_cache", [])
        monkeypatch.setattr(loader, "_ir_cache", [])
        result = asyncio.run(
            create_engine(_FakeRenderer()).generate(
                GenerateRequest(request_id="shared:count", project=_project())
            )
        )
        assert result.trace is not None
        return int(
            next(metric.value for metric in result.trace.metrics if metric.name == f"work.{name}")
        )

    monkeypatch.setattr(loader, "_PAYLOAD_CACHE_MIN_CHARS", 10**9)
    unshared = (counted("document.ir_validate"), counted("semantic.index_build"))
    monkeypatch.setattr(loader, "_PAYLOAD_CACHE_MIN_CHARS", 0)
    shared = (counted("document.ir_validate"), counted("semantic.index_build"))
    assert [unshared, shared] == [(4, 3), (1, 1)]
