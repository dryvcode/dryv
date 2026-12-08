"""With `stream_artifacts` the API reports each artifact while the Engine is still rendering the rest."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import cast

from dryv.engine.contracts.engine import (
    EngineProject,
    GeneratedArtifact,
    GeneratedTextArtifact,
    GenerateRequest,
    GenerationResult,
    TextFile,
    VirtualWorkspace,
)

from dryv.api.contracts.api import (
    ApiGenerationEvent,
    ArtifactCompleted,
    GenerationCompleted,
    GenerationStart,
)
from dryv.api.engine import EnginePort
from dryv.api.server.operations import GenerateOperation

_REQUEST = GenerateRequest(
    request_id="streamed",
    project=EngineProject(
        workspace=VirtualWorkspace(
            files=[TextFile(path="dryv.yaml", content="version: dryv/v1alpha1\n")]
        )
    ),
)


def _artifact(name: str) -> GeneratedTextArtifact:
    return GeneratedTextArtifact(
        id=name,
        pack="demo",
        artifact=name,
        path=f"out/{name}.txt",
        role="rendered",
        content=f"content of {name}\n",
    )


class _GatedEngine:
    """Completes `first`, waits for the gate, then completes `second` and returns."""

    def __init__(self) -> None:
        self.gate = asyncio.Event()
        self.finished = False

    async def generate(
        self,
        request: GenerateRequest,
        *,
        on_artifact: Callable[[GeneratedArtifact], Awaitable[None]] | None = None,
    ) -> GenerationResult:
        first, second = _artifact("first"), _artifact("second")
        if on_artifact is not None:
            await on_artifact(first)
        await self.gate.wait()
        if on_artifact is not None:
            await on_artifact(second)
        self.finished = True
        return GenerationResult(
            request_id=request.request_id, success=True, artifacts=[first, second]
        )


class _PlainEngine:
    """An engine that cannot stream: it has no `on_artifact` parameter."""

    async def generate(self, request: GenerateRequest) -> GenerationResult:
        return GenerationResult(
            request_id=request.request_id,
            success=True,
            artifacts=[_artifact("first"), _artifact("second")],
        )


def _operation(engine: object) -> GenerateOperation:
    return GenerateOperation(cast(EnginePort, engine))


async def _collect(operation: GenerateOperation, stream: bool) -> list[ApiGenerationEvent]:
    start = GenerationStart(request=_REQUEST, stream_artifacts=stream)
    return [event async for event in operation.events(start)]


def test_an_artifact_is_reported_before_the_engine_finishes() -> None:
    async def scenario() -> None:
        engine = _GatedEngine()
        events = _operation(engine).events(GenerationStart(request=_REQUEST, stream_artifacts=True))
        seen: list[ApiGenerationEvent] = []
        async for event in events:
            seen.append(event)
            if isinstance(event, ArtifactCompleted) and event.path == "out/first.txt":
                break
        assert engine.finished is False  # the second artifact has not been produced yet
        engine.gate.set()
        seen.extend([event async for event in events])
        assert [type(event).__name__ for event in seen].count("ArtifactCompleted") == 2
        assert isinstance(seen[-1], GenerationCompleted)

    asyncio.run(scenario())


def test_streamed_and_plain_runs_report_the_same_events() -> None:
    async def scenario() -> None:
        engine = _GatedEngine()
        engine.gate.set()
        streamed = await _collect(_operation(engine), stream=True)
        plain = await _collect(_operation(_PlainEngine()), stream=True)  # falls back: cannot stream
        unstreamed = await _collect(_operation(_open_engine()), stream=False)
        assert streamed == plain == unstreamed

    asyncio.run(scenario())


def _open_engine() -> _GatedEngine:
    engine = _GatedEngine()
    engine.gate.set()
    return engine


def test_closing_the_event_stream_cancels_the_engine_run() -> None:
    async def scenario() -> None:
        engine = _GatedEngine()
        events = _operation(engine).events(GenerationStart(request=_REQUEST, stream_artifacts=True))
        async for event in events:
            if isinstance(event, ArtifactCompleted):
                break
        await cast(AsyncGenerator[object, None], events).aclose()
        engine.gate.set()
        await asyncio.sleep(0.05)
        assert engine.finished is False

    asyncio.run(scenario())
