"""`generate(on_artifact=...)` reports each artifact when it is complete, in plan order, and returns the same result."""

from __future__ import annotations

import asyncio

from dryv.engine.contracts.engine import GeneratedArtifact, GenerateRequest
from dryv.engine.runtime import create_engine
from tests.integration.test_runtime_engine import _FakeRenderer, _project


def test_each_artifact_is_reported_in_plan_order_and_the_result_is_unchanged() -> None:
    reported: list[GeneratedArtifact] = []

    async def sink(artifact: GeneratedArtifact) -> None:
        reported.append(artifact)

    async def run() -> tuple[list[GeneratedArtifact], list[GeneratedArtifact]]:
        request = GenerateRequest(request_id="on-artifact", project=_project())
        streamed = await create_engine(_FakeRenderer()).generate(request, on_artifact=sink)
        plain = await create_engine(_FakeRenderer()).generate(request)
        assert streamed.success and plain.success
        assert streamed.trace is not None and plain.trace is not None
        assert [item.path for item in streamed.artifacts] == [item.path for item in plain.artifacts]
        return list(streamed.artifacts), list(plain.artifacts)

    streamed, plain = asyncio.run(run())
    assert reported and reported == streamed
    assert [item.path for item in streamed] == [item.path for item in plain]
    assert streamed == plain
