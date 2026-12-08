"""Generation operation that adapts engine results into streamed client events."""

from __future__ import annotations

import base64
from collections.abc import AsyncIterator
from dataclasses import dataclass

from dryv.engine.contracts.engine import GeneratedBinaryArtifact, GeneratedTextArtifact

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

_ARTIFACT_CHUNK_SIZE = 64 * 1024


@dataclass(slots=True)
class GenerateOperation:
    engine: EnginePort

    async def events(self, start: GenerationStart) -> AsyncIterator[ApiGenerationEvent]:
        request = start.request
        yield GenerationStarted(request_id=request.request_id)

        try:
            result = await self.engine.generate(request)
            if result.request_id != request.request_id:
                raise RuntimeError("engine generation result returned a different request_id")
        except Exception as exc:
            message = str(exc).strip() or type(exc).__name__
            yield GenerationFailed(request_id=request.request_id, message=message)
            return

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

        for artifact in result.artifacts:
            yield ArtifactStarted(
                request_id=request.request_id,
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
                        request_id=request.request_id,
                        path=artifact.path,
                        content=artifact.content[offset : offset + _ARTIFACT_CHUNK_SIZE],
                        encoding="text",
                    )
            elif isinstance(artifact, GeneratedBinaryArtifact):
                for offset in range(0, len(artifact.content), _ARTIFACT_CHUNK_SIZE):
                    chunk = artifact.content[offset : offset + _ARTIFACT_CHUNK_SIZE]
                    yield ArtifactChunk(
                        request_id=request.request_id,
                        path=artifact.path,
                        content=base64.b64encode(chunk).decode("ascii"),
                        encoding="base64",
                    )

            yield ArtifactCompleted(
                request_id=request.request_id,
                path=artifact.path,
            )

        yield GenerationCompleted(
            request_id=request.request_id,
            trace=result.trace,
            evidence=result.evidence,
            change_analysis=result.change_analysis,
            actions=tuple(result.actions),
        )
