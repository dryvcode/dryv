from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from time import perf_counter

import yaml

from dryv.engine.contracts.engine import (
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
    ValidateRequest,
    ValidationResult,
)
from dryv.engine.contracts.generation.usage import DryvUsage, IRSource, SkillDeclarations
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.authoring.developer_runtime import AuthorDeveloperRuntimeMixin
from dryv.engine.modules.execution.environment import prepare_project
from dryv.engine.modules.generation.action_resolution import (
    ActionResolutionError,
    resolve_project_actions,
)
from dryv.engine.modules.generation.change_analysis import analyze_generation_change
from dryv.engine.modules.generation.context.inspection import context_catalog, context_path
from dryv.engine.modules.generation.context.projection import (
    DemandDrivenContextProjector,
)
from dryv.engine.modules.generation.gc_pause import gc_paused
from dryv.engine.modules.generation.migrations.runtime import MigrationRuntimeMixin
from dryv.engine.modules.generation.packs.developer_runtime import PackDeveloperRuntimeMixin
from dryv.engine.modules.generation.planning import plan_project
from dryv.engine.modules.generation.projection_pool import (
    ProjectionPool,
    configured_workers,
    min_artifacts,
)
from dryv.engine.modules.generation.render_artifact import (
    ArtifactRenderMixin,
    RenderOutcome,
)
from dryv.engine.modules.generation.rendering import RendererPort
from dryv.engine.modules.generation.templates import (
    TemplatePreparationService,
)
from dryv.engine.modules.generation.tracing import GenerationTraceRecorder
from dryv.engine.modules.generation.validate_packs import validate_packs
from dryv.engine.modules.semantic.loading import (
    LoaderError,
    load_project_entrypoint,
    load_workspace_document,
    read_workspace_text,
)
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from dryv.engine.work_counters import work_counted

_ENGINE_VERSION = "0.1.0"

ArtifactSink = Callable[[GeneratedArtifact], Awaitable[None]]


def _diagnostic(code: str, message: str, *, source: str = "engine") -> Diagnostic:
    return Diagnostic(severity="error", code=code, message=message, source=source)


class DryvEngine(
    ArtifactRenderMixin,
    PackDeveloperRuntimeMixin,
    AuthorDeveloperRuntimeMixin,
    MigrationRuntimeMixin,
):
    """Built-in Runtime/Engine implementation used by the runnable Dryv API."""

    def __init__(
        self, renderer: RendererPort | None = None, *, projection_workers: int | None = None
    ) -> None:
        self._renderer = renderer
        # None: the environment (DRYV_ENGINE_PROJECTION_WORKERS), else none. 0 or 1: in-process.
        self._projection_workers = projection_workers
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
        validation = await self._validate_sources(request)
        if not validation.valid:
            return validation
        with work_counted(), gc_paused():
            return await validate_packs(request, validation, self._templates, self._renderer)

    async def _validate_sources(self, request: ValidateRequest) -> ValidationResult:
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

        if entrypoint.skills is not None and entrypoint.skills.file is not None:
            try:
                SkillDeclarations.model_validate(
                    yaml.safe_load(
                        read_workspace_text(request.project.workspace, entrypoint.skills.file)
                    )
                )
            except (LoaderError, ValueError, yaml.YAMLError) as exc:
                return ValidationResult(
                    request_id=request.request_id,
                    valid=False,
                    diagnostics=[_diagnostic("usage.skills.invalid", str(exc), source="usage")],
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
        with work_counted(), gc_paused():
            return await self._plan(request)

    async def _plan(self, request: PlanRequest) -> PlanResult:
        validation = await self._validate_sources(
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
            deliveries=list(plan.deliveries) if plan.success else [],
            diagnostics=list(plan.diagnostics),
        )

    def context_catalog(self) -> ContextCatalog:
        """The template context vocabulary: roots and typed fields, from the registries."""
        return context_catalog()

    def context_path(self, path: str) -> ContextPathResult:
        """Resolve one canonical context path, or explain why it is invalid."""
        return context_path(path)

    async def generate(
        self, request: GenerateRequest, *, on_artifact: ArtifactSink | None = None
    ) -> GenerationResult:
        """Generate the artifacts of a project.

        `on_artifact`, when given, is awaited with each artifact as soon as it is complete, in plan order, so a
        caller can report or write it while later artifacts are still rendering. The returned result still
        carries every artifact and the full trace.
        """
        pools: list[ProjectionPool] = []
        try:
            with work_counted(), gc_paused():
                return await self._generate(request, pools, on_artifact)
        finally:
            for pool in pools:
                pool.close()

    async def _generate(
        self,
        request: GenerateRequest,
        pools: list[ProjectionPool],
        on_artifact: ArtifactSink | None = None,
    ) -> GenerationResult:
        validate_started = perf_counter()
        validation = await self._validate_sources(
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

        pool: ProjectionPool | None = None
        workers = configured_workers(self._projection_workers)
        if workers and len(plan.artifacts) >= min_artifacts():
            # Started only for a large plan, in the background; until the workers are ready (a few seconds)
            # artifacts are projected here, so a plan that is not large enough never pays for them.
            pool = ProjectionPool.start(request.project, workers)
            pool.activate(plan)
            pools.append(pool)
        trace = await asyncio.to_thread(GenerationTraceRecorder, request.project, plan)
        trace.stage_duration("validate", validate_ms)
        trace.stage_duration("plan", plan_ms)
        render_started = perf_counter()
        generated: list[GeneratedArtifact] = []
        streamed = 0  # how many of `generated` went to `on_artifact`
        # Rendered artifacts are prepared, projected and rendered concurrently; results are
        # consumed below in plan order, so output and trace stay deterministic.
        renderer = self._renderer
        limit = asyncio.Semaphore(_RENDER_CONCURRENCY)
        pending: dict[int, asyncio.Task[RenderOutcome]] = {}
        if renderer is not None:
            for index, artifact in enumerate(plan.artifacts):
                if artifact.mode != "raw":
                    pending[index] = asyncio.ensure_future(
                        self._render_artifact(request, plan, artifact, index, renderer, limit, pool)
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
                if on_artifact is not None and len(generated) > streamed:
                    await on_artifact(generated[-1])
                    streamed = len(generated)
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
            if on_artifact is not None:
                await on_artifact(generated[-1])
                streamed = len(generated)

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


def create_engine(
    renderer: RendererPort | None = None, *, projection_workers: int | None = None
) -> DryvEngine:
    """Create the built-in Dryv Engine used by ``dryv-api serve`."""

    return DryvEngine(renderer=renderer, projection_workers=projection_workers)
