"""Rendering one planned artifact: analysis, context projection (in-process or in a worker), render."""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from time import perf_counter

from dryv.engine.contracts.engine import Diagnostic, GenerateRequest, SourceLocation, TracePhase
from dryv.engine.modules.generation.context.projection import (
    ContextProjectionError,
    ContextProjectionResult,
    DemandDrivenContextProjector,
)
from dryv.engine.modules.generation.planning import GenerationPlan
from dryv.engine.modules.generation.planning.models import PlannedFileArtifact
from dryv.engine.modules.generation.projection_pool import ProjectionPool
from dryv.engine.modules.generation.rendering import RendererPort, RendererRequest, RendererResponse
from dryv.engine.modules.generation.rendering.cache import render_cache_key
from dryv.engine.modules.generation.templates import (
    PreparedTemplateAnalysis,
    TemplatePreparationError,
    TemplatePreparationService,
)


def _diagnostic(code: str, message: str, *, source: str = "engine") -> Diagnostic:
    return Diagnostic(severity="error", code=code, message=message, source=source)


@dataclass(slots=True)
class RenderOutcome:
    durations: list[tuple[TracePhase, float]]
    prepared: PreparedTemplateAnalysis | None = None
    projection: ContextProjectionResult | None = None
    rendered: RendererResponse | None = None
    render_cache_hit: bool = False
    failure: Diagnostic | None = None


def template_failure(artifact: PlannedFileArtifact, error: TemplatePreparationError) -> Diagnostic:
    line = re.search(r"\bline ([1-9][0-9]{0,8})\b", str(error))
    return Diagnostic(
        severity="error",
        code=error.code,
        source="generator",
        message=f"Pack {artifact.pack}, template {artifact.source_path} for {artifact.workspace_path}: {error}",
        location=SourceLocation(path=artifact.source_path, line=int(line[1]) if line else None),
    )


class ArtifactRenderMixin:
    _templates: TemplatePreparationService
    _contexts: DemandDrivenContextProjector
    _render_cache: dict[str, str]

    async def _render_artifact(
        self,
        request: GenerateRequest,
        plan: GenerationPlan,
        artifact: PlannedFileArtifact,
        index: int,
        renderer: RendererPort,
        limit: asyncio.Semaphore,
        pool: ProjectionPool | None = None,
    ) -> RenderOutcome:
        outcome = RenderOutcome(durations=[])
        async with limit:
            try:
                started = perf_counter()
                outcome.prepared = await self._templates.prepare(
                    request.project, plan, artifact, renderer
                )
                outcome.durations.append(("analysis", (perf_counter() - started) * 1000))
                started = perf_counter()
                projected = (
                    None
                    if pool is None
                    else await pool.project(index, outcome.prepared.analysis.requirements)
                )
                outcome.projection = (
                    projected
                    if projected is not None
                    else self._contexts.project_with_evidence(
                        request.project,
                        plan,
                        artifact,
                        outcome.prepared.requirements,
                    )
                )
                outcome.durations.append(("context", (perf_counter() - started) * 1000))
            except TemplatePreparationError as exc:
                outcome.failure = template_failure(artifact, exc)
                return outcome
            except ContextProjectionError as exc:
                outcome.failure = _diagnostic(exc.code, str(exc), source="context")
                return outcome
            try:
                render_key = render_cache_key(artifact, outcome.prepared, outcome.projection)
                cached = self._render_cache.get(render_key)
                if cached is not None:
                    outcome.rendered = RendererResponse(
                        request_id=f"{request.request_id}:render:{index}",
                        identity=outcome.prepared.analysis.identity,
                        content=cached,
                    )
                    outcome.render_cache_hit = True
                    outcome.durations.append(("render", 0.0))
                else:
                    started = perf_counter()
                    outcome.rendered = await renderer.render(
                        RendererRequest(
                            request_id=f"{request.request_id}:render:{index}",
                            snapshot=outcome.prepared.snapshot,
                            identity=outcome.prepared.analysis.identity,
                            context=outcome.projection.context,
                        )
                    )
                    self._render_cache[render_key] = outcome.rendered.content
                    outcome.durations.append(("render", (perf_counter() - started) * 1000))
                    outcome.render_cache_hit = False
            except Exception as exc:
                outcome.failure = _diagnostic(
                    "generator.render_failed",
                    f"Template {artifact.source_path} of pack {artifact.pack} failed: "
                    f"{str(exc) or type(exc).__name__}",
                    source="generator",
                )
        return outcome
