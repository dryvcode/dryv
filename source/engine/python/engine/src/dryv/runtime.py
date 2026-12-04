from __future__ import annotations

import asyncio
from dataclasses import dataclass
from time import perf_counter

from dryv.contracts.engine import (
    BinaryFile,
    ContextCatalog,
    ContextPathResult,
    Diagnostic,
    EngineCapabilities,
    EngineOperation,
    EngineWorkflow,
    GeneratedArtifact,
    GeneratedBinaryArtifact,
    GeneratedTextArtifact,
    GenerateRequest,
    GenerationEvidence,
    GenerationResult,
    PlanRequest,
    PlanResult,
    PrepareRequest,
    PrepareResult,
    TextFile,
    TracePhase,
    ValidateRequest,
    ValidationResult,
)
from dryv.contracts.generation.usage import DryvUsage, IRSource
from dryv.contracts.semantic import DryvIR
from dryv.modules.authoring.developer_runtime import AuthorDeveloperRuntimeMixin
from dryv.modules.execution.environment import prepare_project
from dryv.modules.generation.action_resolution import ActionResolutionError, resolve_project_actions
from dryv.modules.generation.change_analysis import analyze_generation_change
from dryv.modules.generation.context.inspection import context_catalog, context_path
from dryv.modules.generation.context.projection import (
    ContextProjectionError,
    ContextProjectionResult,
    DemandDrivenContextProjector,
)
from dryv.modules.generation.migrations.runtime import MigrationRuntimeMixin
from dryv.modules.generation.packs.developer_runtime import PackDeveloperRuntimeMixin
from dryv.modules.generation.planning import GenerationPlan, plan_project
from dryv.modules.generation.planning.models import PlannedFileArtifact
from dryv.modules.generation.rendering import RendererPort, RendererRequest, RendererResponse
from dryv.modules.generation.rendering.cache import render_cache_key
from dryv.modules.generation.templates import (
    PreparedTemplateAnalysis,
    TemplatePreparationError,
    TemplatePreparationService,
)
from dryv.modules.generation.tracing import GenerationTraceRecorder
from dryv.modules.semantic.loading import (
    LoaderError,
    load_project_entrypoint,
    load_workspace_document,
)
from dryv.modules.semantic.validation import validate_runtime_ir

_ENGINE_VERSION = "0.1.0"


def _diagnostic(code: str, message: str, *, source: str = "engine") -> Diagnostic:
    return Diagnostic(severity="error", code=code, message=message, source=source)


class DryvEngine(PackDeveloperRuntimeMixin, AuthorDeveloperRuntimeMixin, MigrationRuntimeMixin):
    """Built-in Runtime/Engine implementation used by the runnable Dryv API."""

    def __init__(self, renderer: RendererPort | None = None) -> None:
        self._renderer = renderer
        self._templates = TemplatePreparationService()
        self._contexts = DemandDrivenContextProjector()
        self._render_cache: dict[str, str] = {}

    def capabilities(self) -> EngineCapabilities:
        operations: list[EngineOperation] = ["prepare", "validate", "plan"]
        workflows: list[EngineWorkflow] = [
            "project.validate",
            "project.plan",
            "pack.validate",
            "author.validate",
            "author.test",
        ]
        if self._renderer is not None:
            operations.append("generate")
            workflows.extend(["project.generate", "pack.test"])
        return EngineCapabilities(
            engine_version=_ENGINE_VERSION,
            workflows=workflows,
            operations=operations,
        )

    async def prepare(self, request: PrepareRequest) -> PrepareResult:
        return prepare_project(request)

    async def validate(self, request: ValidateRequest) -> ValidationResult:
        # Validation is seconds of pure computation on a large project. It runs in a thread so the event loop
        # keeps serving the connection (WebSocket pings, other requests) while it works.
        return await asyncio.to_thread(self._validate_sync, request)

    def _validate_sync(self, request: ValidateRequest) -> ValidationResult:
        try:
            entrypoint = load_project_entrypoint(request.project)
        except LoaderError as exc:
            return ValidationResult(
                request_id=request.request_id,
                valid=False,
                diagnostics=[_diagnostic("usage.invalid", str(exc), source="usage")],
            )

        if not isinstance(entrypoint, DryvUsage):
            return ValidationResult(
                request_id=request.request_id,
                valid=False,
                diagnostics=[
                    _diagnostic(
                        "usage.wrong_document",
                        (
                            f"engine entrypoint '{request.project.entrypoint}' must be "
                            "a dryv.usage document"
                        ),
                        source="usage",
                    )
                ],
            )

        valid = True
        diagnostics: list[Diagnostic] = []
        for source_name, source in entrypoint.referenced_authoring_sources().items():
            if not isinstance(source, IRSource):
                return ValidationResult(
                    request_id=request.request_id,
                    valid=False,
                    diagnostics=[
                        _diagnostic(
                            "usage.author_not_materialized",
                            (
                                f"authoring source '{source_name}' must be compiled to "
                                "canonical Runtime IR before validation"
                            ),
                            source="authoring",
                        )
                    ],
                )

            try:
                document = load_workspace_document(request.project.workspace, source.path)
            except LoaderError as exc:
                return ValidationResult(
                    request_id=request.request_id,
                    valid=False,
                    diagnostics=[_diagnostic("runtime.ir.invalid", str(exc), source="runtime")],
                )

            if not isinstance(document, DryvIR):
                return ValidationResult(
                    request_id=request.request_id,
                    valid=False,
                    diagnostics=[
                        _diagnostic(
                            "runtime.ir.wrong_document",
                            f"usage source '{source.path}' must resolve to Canonical Runtime IR",
                            source="runtime",
                        )
                    ],
                )

            result = validate_runtime_ir(document)
            valid = valid and result.valid
            diagnostics.extend(
                Diagnostic(
                    severity=item.severity,
                    code=item.code,
                    message=item.message,
                    source="runtime",
                )
                for item in result.diagnostics
            )
        return ValidationResult(
            request_id=request.request_id,
            valid=valid,
            diagnostics=diagnostics,
        )

    async def plan(self, request: PlanRequest) -> PlanResult:
        validation = await self.validate(
            ValidateRequest(request_id=f"{request.request_id}:validate", project=request.project)
        )
        if not validation.valid:
            return PlanResult(
                request_id=request.request_id,
                success=False,
                diagnostics=list(validation.diagnostics),
            )

        plan = await asyncio.to_thread(plan_project, request.project)
        return PlanResult(
            request_id=request.request_id,
            success=plan.success,
            artifacts=plan.public_artifacts() if plan.success else [],
            diagnostics=list(plan.diagnostics),
        )

    async def _render_artifact(
        self,
        request: GenerateRequest,
        plan: GenerationPlan,
        artifact: PlannedFileArtifact,
        index: int,
        renderer: RendererPort,
        limit: asyncio.Semaphore,
    ) -> _RenderOutcome:
        outcome = _RenderOutcome(durations=[])
        async with limit:
            try:
                started = perf_counter()
                outcome.prepared = await self._templates.prepare(
                    request.project, plan, artifact, renderer
                )
                outcome.durations.append(("analysis", (perf_counter() - started) * 1000))
                started = perf_counter()
                outcome.projection = self._contexts.project_with_evidence(
                    request.project,
                    plan,
                    artifact,
                    outcome.prepared.requirements,
                )
                outcome.durations.append(("context", (perf_counter() - started) * 1000))
            except TemplatePreparationError as exc:
                outcome.failure = _diagnostic(exc.code, str(exc), source="generator")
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
                    str(exc) or type(exc).__name__,
                    source="generator",
                )
        return outcome

    def context_catalog(self) -> ContextCatalog:
        """The template context vocabulary: roots and typed fields, from the registries."""
        return context_catalog()

    def context_path(self, path: str) -> ContextPathResult:
        """Resolve one canonical context path, or explain why it is invalid."""
        return context_path(path)

    async def generate(self, request: GenerateRequest) -> GenerationResult:
        validate_started = perf_counter()
        validation = await self.validate(
            ValidateRequest(request_id=f"{request.request_id}:validate", project=request.project)
        )
        if not validation.valid:
            return GenerationResult(
                request_id=request.request_id,
                success=False,
                diagnostics=list(validation.diagnostics),
            )

        validate_ms = (perf_counter() - validate_started) * 1000
        plan_started = perf_counter()
        plan = await asyncio.to_thread(plan_project, request.project)
        plan_ms = (perf_counter() - plan_started) * 1000
        if not plan.success:
            return GenerationResult(
                request_id=request.request_id,
                success=False,
                diagnostics=list(plan.diagnostics),
            )

        trace = await asyncio.to_thread(GenerationTraceRecorder, request.project, plan)
        trace.stage_duration("validate", validate_ms)
        trace.stage_duration("plan", plan_ms)
        render_started = perf_counter()
        generated: list[GeneratedArtifact] = []
        # Rendered artifacts are prepared, projected and rendered concurrently; results are
        # consumed below in plan order, so output and trace stay deterministic.
        renderer = self._renderer
        limit = asyncio.Semaphore(_RENDER_CONCURRENCY)
        pending: dict[int, asyncio.Task[_RenderOutcome]] = {}
        if renderer is not None:
            for index, artifact in enumerate(plan.artifacts):
                if artifact.mode != "raw":
                    pending[index] = asyncio.ensure_future(
                        self._render_artifact(request, plan, artifact, index, renderer, limit)
                    )
        for index, artifact in enumerate(plan.artifacts):
            if artifact.mode == "raw":
                source = next(
                    (
                        resource
                        for resource in request.project.workspace.files
                        if resource.path == artifact.source_path
                    ),
                    None,
                )
                if source is None:
                    diagnostic = _diagnostic(
                        "generator.source_missing",
                        f"planned source {artifact.source_path!r} is unavailable",
                        source="generator",
                    )
                    trace.diagnostic(diagnostic)
                    return GenerationResult(
                        request_id=request.request_id,
                        success=False,
                        diagnostics=[
                            *plan.diagnostics,
                            diagnostic,
                        ],
                        trace=trace.finish(),
                    )
                if isinstance(source, TextFile):
                    references = trace.record_raw(artifact, source.content)
                    generated.append(
                        GeneratedTextArtifact(
                            id=artifact.identity.stable_id,
                            pack=artifact.pack,
                            artifact=artifact.identity.stable_id,
                            ownership=artifact.ownership,
                            path=artifact.workspace_path,
                            role="raw",
                            content=source.content,
                            trace=references,
                        )
                    )
                elif isinstance(source, BinaryFile):
                    references = trace.record_raw(artifact, source.content)
                    generated.append(
                        GeneratedBinaryArtifact(
                            id=artifact.identity.stable_id,
                            pack=artifact.pack,
                            artifact=artifact.identity.stable_id,
                            ownership=artifact.ownership,
                            path=artifact.workspace_path,
                            role="raw",
                            content=source.content,
                            trace=references,
                        )
                    )
                continue

            if self._renderer is None:
                diagnostic = _diagnostic(
                    "engine.renderer_unavailable",
                    (
                        f"rendered artifact {artifact.workspace_path!r} requires "
                        "a configured template renderer provider"
                    ),
                    source="generator",
                )
                trace.diagnostic(diagnostic)
                return GenerationResult(
                    request_id=request.request_id,
                    success=False,
                    artifacts=[],
                    diagnostics=[
                        *plan.diagnostics,
                        diagnostic,
                    ],
                    trace=trace.finish(),
                )

            outcome = await pending[index]
            for phase, milliseconds in outcome.durations:
                trace.phase_duration(phase, artifact.identity.stable_id, milliseconds)
            trace.render_cache(
                artifact.identity.stable_id,
                hit=outcome.render_cache_hit,
            )
            if outcome.failure is not None:
                for task in pending.values():
                    task.cancel()
                trace.diagnostic(outcome.failure)
                return GenerationResult(
                    request_id=request.request_id,
                    success=False,
                    artifacts=[],
                    diagnostics=[
                        *plan.diagnostics,
                        outcome.failure,
                    ],
                    trace=trace.finish(),
                )
            prepared = outcome.prepared
            projection = outcome.projection
            rendered = outcome.rendered
            assert prepared is not None and projection is not None and rendered is not None

            references = trace.record_rendered(
                artifact,
                prepared,
                projection,
                rendered.content,
            )
            generated.append(
                GeneratedTextArtifact(
                    id=artifact.identity.stable_id,
                    pack=artifact.pack,
                    artifact=artifact.identity.stable_id,
                    ownership=artifact.ownership,
                    path=artifact.workspace_path,
                    role="rendered",
                    content=rendered.content,
                    trace=references,
                )
            )

        trace.stage_duration("render", (perf_counter() - render_started) * 1000)
        try:
            actions = resolve_project_actions(request.project, plan)
        except ActionResolutionError as exc:
            diagnostic = _diagnostic(exc.code, str(exc), source="usage")
            trace.diagnostic(diagnostic)
            return GenerationResult(
                request_id=request.request_id,
                success=False,
                artifacts=[],
                diagnostics=[*plan.diagnostics, diagnostic],
                trace=trace.finish(),
            )
        finished_trace = trace.finish()
        evidence = GenerationEvidence(trace=finished_trace, artifacts=plan.public_artifacts())
        return GenerationResult(
            request_id=request.request_id,
            success=True,
            artifacts=generated,
            diagnostics=list(plan.diagnostics),
            trace=finished_trace,
            evidence=evidence,
            change_analysis=(
                analyze_generation_change(request.previous_trace, finished_trace, None, evidence)
                if request.previous_trace is not None
                else None
            ),
            actions=actions,
        )


_RENDER_CONCURRENCY = 64


@dataclass(slots=True)
class _RenderOutcome:
    durations: list[tuple[TracePhase, float]]
    prepared: PreparedTemplateAnalysis | None = None
    projection: ContextProjectionResult | None = None
    rendered: RendererResponse | None = None
    render_cache_hit: bool = False
    failure: Diagnostic | None = None


def create_engine(renderer: RendererPort | None = None) -> DryvEngine:
    """Create the built-in Dryv Engine used by ``dryv-api serve`."""

    return DryvEngine(renderer=renderer)
