"""Generation operation that adapts engine results into streamed client events."""

from __future__ import annotations

import asyncio
import base64
import inspect
import logging
import os
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Protocol, cast

from dryv.engine.contracts.engine import (
    GeneratedArtifact,
    GeneratedBinaryArtifact,
    GeneratedTextArtifact,
    GenerateRequest,
    GenerationResult,
)

from dryv.api.contracts.api import (
    ApiGenerationEvent,
    ArtifactChunk,
    ArtifactCompleted,
    ArtifactStarted,
    GenerationCompleted,
    GenerationDiagnostic,
    GenerationFailed,
    GenerationStart,
    GenerationStarted,
)
from dryv.api.engine import EnginePort
from dryv.api.server.observability import log

_ARTIFACT_CHUNK_SIZE = 64 * 1024


class _StreamingEngine(Protocol):
    """An engine that reports each artifact as it completes (the Dryv Engine does)."""

    async def generate(
        self,
        request: GenerateRequest,
        *,
        on_artifact: Callable[[GeneratedArtifact], Awaitable[None]],
    ) -> GenerationResult: ...


def _can_stream(engine: EnginePort) -> bool:
    return "on_artifact" in inspect.signature(engine.generate).parameters


def _artifact_events(request_id: str, artifact: GeneratedArtifact) -> Iterator[ApiGenerationEvent]:
    yield ArtifactStarted(
        request_id=request_id,
        id=artifact.id,
        pack=artifact.pack,
        artifact=artifact.artifact,
        path=artifact.path,
        action=artifact.action,
        role=artifact.role,
        kind=artifact.kind,
        trace=tuple(artifact.trace),
        ownership=getattr(artifact, "ownership", "managed"),
    )

    if isinstance(artifact, GeneratedTextArtifact):
        for offset in range(0, len(artifact.content), _ARTIFACT_CHUNK_SIZE):
            yield ArtifactChunk(
                request_id=request_id,
                path=artifact.path,
                content=artifact.content[offset : offset + _ARTIFACT_CHUNK_SIZE],
                encoding="text",
            )
    elif isinstance(artifact, GeneratedBinaryArtifact):
        for offset in range(0, len(artifact.content), _ARTIFACT_CHUNK_SIZE):
            chunk = artifact.content[offset : offset + _ARTIFACT_CHUNK_SIZE]
            yield ArtifactChunk(
                request_id=request_id,
                path=artifact.path,
                content=base64.b64encode(chunk).decode("ascii"),
                encoding="base64",
            )

    yield ArtifactCompleted(request_id=request_id, path=artifact.path)


DUMP_PROJECT_ENV = "DRYV_API_DUMP_PROJECT"


def _dump_project(start: GenerationStart) -> None:
    """Developer aid: write the project of a generation request to a folder named by DRYV_API_DUMP_PROJECT.

    The file is the exact project the Engine receives (workspace files, built Runtime IR and materialized
    packs), so it can be replayed by the opt-in large conformance case without the original repository."""
    folder = os.environ.get(DUMP_PROJECT_ENV, "").strip()
    if not folder:
        return
    target = Path(folder)
    target.mkdir(parents=True, exist_ok=True)
    (target / "project.json").write_text(start.request.project.model_dump_json(), encoding="utf-8")


@dataclass(slots=True)
class GenerateOperation:
    engine: EnginePort

    async def events(self, start: GenerationStart) -> AsyncIterator[ApiGenerationEvent]:
        request = start.request
        _dump_project(start)
        yield GenerationStarted(request_id=request.request_id)

        streaming = start.stream_artifacts and _can_stream(self.engine)
        began = perf_counter()
        first_logged = False
        queue: asyncio.Queue[GeneratedArtifact] = asyncio.Queue()
        task: asyncio.Task[GenerationResult]
        if streaming:
            # Artifacts reach the client as the Engine completes them, not after the whole run.
            task = asyncio.ensure_future(
                cast(_StreamingEngine, self.engine).generate(request, on_artifact=queue.put)
            )
        else:
            task = asyncio.ensure_future(self.engine.generate(request))
        try:
            while streaming:
                getter = asyncio.ensure_future(queue.get())
                done, _ = await asyncio.wait({task, getter}, return_when=asyncio.FIRST_COMPLETED)
                if getter in done:
                    if not first_logged:
                        first_logged = True
                        log(
                            logging.INFO,
                            "Generate",
                            "First artifact streamed",
                            details=(("after", f"{perf_counter() - began:.2f}s"),),
                        )
                    for event in _artifact_events(request.request_id, getter.result()):
                        yield event
                    continue
                getter.cancel()
                break
            while not queue.empty():
                for event in _artifact_events(request.request_id, queue.get_nowait()):
                    yield event
            result = await task
            if result.request_id != request.request_id:
                raise RuntimeError("engine generation result returned a different request_id")
        except Exception as exc:
            message = str(exc).strip() or type(exc).__name__
            yield GenerationFailed(request_id=request.request_id, message=message)
            return
        finally:
            if not task.done():
                task.cancel()

        for diagnostic in result.diagnostics:
            yield GenerationDiagnostic(
                request_id=request.request_id,
                diagnostic=diagnostic,
            )

        if not result.success:
            message = next(
                (
                    diagnostic.message
                    for diagnostic in result.diagnostics
                    if diagnostic.severity == "error"
                ),
                "engine generation failed",
            )
            yield GenerationFailed(
                request_id=request.request_id,
                message=message,
                trace=result.trace,
            )
            return

        if not streaming:
            for artifact in result.artifacts:
                for event in _artifact_events(request.request_id, artifact):
                    yield event

        yield GenerationCompleted(
            request_id=request.request_id,
            trace=result.trace,
            evidence=result.evidence,
            change_analysis=result.change_analysis,
            actions=tuple(result.actions),
        )
