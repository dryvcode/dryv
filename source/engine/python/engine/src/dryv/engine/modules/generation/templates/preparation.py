from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from pydantic import TypeAdapter

from dryv.engine.contracts.engine import EngineProject
from dryv.engine.contracts.generation.packs import DryvPack, SelectionScope, SelectionSubject
from dryv.engine.contracts.generation.templates import (
    RendererConfiguration,
    RendererProvider,
    TemplateAnalysisResult,
    TemplateResource,
    TemplateSnapshot,
)
from dryv.engine.modules.generation.planning.graph.lookup import invocation_by_identity
from dryv.engine.modules.generation.planning.models import (
    ExportPartition,
    GenerationPlan,
    PlannedFileArtifact,
    PlannedPack,
    SelectionPartition,
    TemplateInvocationPlan,
)
from dryv.engine.modules.generation.rendering import RendererPort
from dryv.engine.modules.semantic.loading import load_workspace_document, read_workspace_text

from .analysis import AnalysisCache
from .paths import (
    ContextRequestError,
    DeclaredInput,
    InvocationEnvelope,
    ValidatedRequirements,
    validate_requirements,
)


class TemplatePreparationError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class PreparedTemplateAnalysis:
    artifact: PlannedFileArtifact
    snapshot: TemplateSnapshot
    analysis: TemplateAnalysisResult
    requirements: ValidatedRequirements
    envelope: InvocationEnvelope


def _planned_pack(plan: GenerationPlan, artifact: PlannedFileArtifact) -> PlannedPack:
    for pack in plan.packs:
        if pack.activation == artifact.pack:
            return pack
    raise TemplatePreparationError(
        "generator.pack_missing",
        f"planned artifact {artifact.identity.stable_id!r} references missing pack {artifact.pack!r}",
    )


def _invocation(
    plan: GenerationPlan,
    artifact: PlannedFileArtifact,
) -> TemplateInvocationPlan | None:
    if artifact.invocation is None:
        return None
    invocation = invocation_by_identity(plan, artifact.invocation)
    if invocation is not None:
        return invocation
    raise TemplatePreparationError(
        "generator.invocation_missing",
        (
            f"planned artifact {artifact.identity.stable_id!r} references missing invocation "
            f"{artifact.invocation.stable_id!r}"
        ),
    )


def _relative_to_boundary(source: str, boundary: str) -> str:
    source_parts = PurePosixPath(source).parts
    boundary_parts = PurePosixPath(boundary).parts
    if source_parts[: len(boundary_parts)] != boundary_parts:
        raise TemplatePreparationError(
            "generator.template_boundary_invalid",
            f"template resource {source!r} is outside source boundary {boundary!r}",
        )
    relative = PurePosixPath(*source_parts[len(boundary_parts) :])
    value = str(relative)
    if value in {"", "."}:
        raise TemplatePreparationError(
            "generator.template_resource_invalid",
            f"template resource {source!r} does not name a file below {boundary!r}",
        )
    return value


def _snapshot_source(
    artifact: PlannedFileArtifact,
    invocation: TemplateInvocationPlan | None,
) -> str:
    if artifact.template_key is None:
        return artifact.source_resource.source_relative_path
    if invocation is None:
        raise TemplatePreparationError(
            "generator.invocation_missing",
            f"template artifact {artifact.identity.stable_id!r} has no invocation",
        )
    return _relative_to_boundary(
        artifact.source_resource.source_relative_path,
        invocation.source_boundary,
    )


@dataclass(slots=True)
class _SnapshotCache:
    """Snapshot pieces shared by the artifacts of one plan (same project and plan objects).

    Every artifact of a template sees the same resource closure, so reading and hashing it once per
    (pack, template) instead of once per artifact keeps preparation linear in the plan size."""

    project: EngineProject
    plan: GenerationPlan
    resources: dict[tuple[str, str | None], dict[str, TemplateResource]]
    snapshots: dict[tuple[object, ...], TemplateSnapshot]


_snapshot_cache: _SnapshotCache | None = None


def _snapshot_resources(
    project: EngineProject,
    plan: GenerationPlan,
    artifact: PlannedFileArtifact,
) -> dict[str, TemplateResource]:
    resources_by_source: dict[str, TemplateResource] = {}
    physical_sources: set[str] = set()

    for candidate in plan.artifacts:
        if candidate.pack != artifact.pack or candidate.source_resource.binary:
            continue
        if artifact.template_key is None:
            if candidate.template_key is not None:
                continue
        elif candidate.template_key not in {None, artifact.template_key}:
            continue

        source_path = candidate.source_resource.source_path
        if source_path in physical_sources:
            continue
        physical_sources.add(source_path)

        if candidate.template_key is None:
            source = candidate.source_resource.source_relative_path
        else:
            candidate_invocation = _invocation(plan, candidate)
            if candidate_invocation is None:
                raise TemplatePreparationError(
                    "generator.invocation_missing",
                    f"template resource {source_path!r} has no invocation",
                )
            source = _relative_to_boundary(
                candidate.source_resource.source_relative_path,
                candidate_invocation.source_boundary,
            )

        resource = TemplateResource.create(
            source,
            read_workspace_text(project.workspace, source_path),
        )
        previous = resources_by_source.get(source)
        if previous is not None and previous != resource:
            raise TemplatePreparationError(
                "generator.template_resource_collision",
                f"snapshot resource name {source!r} resolves to more than one pack resource",
            )
        resources_by_source[source] = resource
    return resources_by_source


def build_template_snapshot(
    project: EngineProject,
    plan: GenerationPlan,
    artifact: PlannedFileArtifact,
    provider: RendererProvider,
) -> TemplateSnapshot:
    global _snapshot_cache
    if artifact.mode != "rendered" or artifact.renderer is None:
        raise TemplatePreparationError(
            "generator.template_not_rendered",
            f"artifact {artifact.identity.stable_id!r} is not a rendered template artifact",
        )
    if provider.name != artifact.renderer:
        raise TemplatePreparationError(
            "generator.renderer_provider_mismatch",
            f"artifact renderer {artifact.renderer!r} resolved provider {provider.name!r}",
        )

    cache = _snapshot_cache
    if cache is None or cache.project is not project or cache.plan is not plan:
        cache = _SnapshotCache(project, plan, {}, {})
        _snapshot_cache = cache

    invocation = _invocation(plan, artifact)
    resource_key = (artifact.pack, artifact.template_key)
    cached_resources = cache.resources.get(resource_key)
    if cached_resources is None:
        resources_by_source = _snapshot_resources(project, plan, artifact)
        cache.resources[resource_key] = resources_by_source
        cached_resources = resources_by_source
    resources_by_source = cached_resources

    root = _snapshot_source(artifact, invocation)
    if root not in resources_by_source:
        raise TemplatePreparationError(
            "generator.template_root_missing",
            f"snapshot root {root!r} is not present in supplied resources",
        )

    snapshot_key = (
        resource_key,
        root,
        provider.name,
        provider.version,
        provider.analysis,
        provider.strict,
        provider.hermetic,
        provider.helpers_version,
    )
    snapshot = cache.snapshots.get(snapshot_key)
    if snapshot is None:
        snapshot = TemplateSnapshot(
            provider=provider,
            configuration=RendererConfiguration(),
            root=root,
            resources=tuple(resources_by_source[key] for key in sorted(resources_by_source)),
        )
        cache.snapshots[snapshot_key] = snapshot
    return snapshot


_inputs_cache: tuple[EngineProject, dict[str, tuple[DeclaredInput, ...]]] | None = None


def _declared_inputs(project: EngineProject, manifest_path: str) -> tuple[DeclaredInput, ...]:
    """The inputs a pack declares. Every artifact of a pack asks for the same manifest, so it is parsed
    once per pack for the project in use instead of once per artifact."""
    global _inputs_cache
    cached = _inputs_cache
    if cached is None or cached[0] is not project:
        cached = (project, {})
        _inputs_cache = cached
    inputs = cached[1].get(manifest_path)
    if inputs is None:
        document = load_workspace_document(project.workspace, manifest_path)
        if not isinstance(document, DryvPack):
            raise TemplatePreparationError(
                "generator.pack_invalid",
                f"{manifest_path!r} no longer resolves to the planned Dryv pack",
            )
        inputs = tuple(
            DeclaredInput(name, declaration)
            for name, declaration in sorted(document.inputs.items())
        )
        cached[1][manifest_path] = inputs
    return inputs


def build_invocation_envelope(
    project: EngineProject,
    plan: GenerationPlan,
    artifact: PlannedFileArtifact,
) -> InvocationEnvelope:
    pack = _planned_pack(plan, artifact)
    manifest_path = f"{pack.pack_root.rstrip('/')}/dryv.pack.yaml"
    declared_inputs = _declared_inputs(project, manifest_path)

    subject: SelectionSubject | None = None
    scope: SelectionScope | None = None
    if isinstance(artifact.partition, SelectionPartition):
        subject = artifact.partition.subject
        scope = artifact.partition.scope
    elif isinstance(artifact.partition, ExportPartition):
        represented_subjects = {item.subject for item in artifact.partition.represented_subjects}
        unique_subject = (
            next(iter(represented_subjects)) if len(represented_subjects) == 1 else None
        )
        if artifact.partition.axis.kind == "subject":
            subject = TypeAdapter(SelectionSubject).validate_python(artifact.partition.axis.subject)
            scope = "each"
        elif artifact.partition.axis.kind == "all" and unique_subject is not None:
            subject = TypeAdapter(SelectionSubject | None).validate_python(unique_subject)
            scope = "all"
        elif artifact.partition.axis.kind == "feature":
            subject = TypeAdapter(SelectionSubject | None).validate_python(unique_subject)
            scope = "collects.feature"
        elif artifact.partition.axis.kind == "scope":
            subject = TypeAdapter(SelectionSubject | None).validate_python(unique_subject)
            scope = "collects.scope"
        elif artifact.partition.axis.kind == "group":
            subject = TypeAdapter(SelectionSubject | None).validate_python(unique_subject)
            scope = "collects.group"

    return InvocationEnvelope(
        subject=subject,
        scope=scope,
        inputs=declared_inputs,
        symbol_keys=tuple(
            sorted(symbol.key for symbol in artifact.symbols if symbol.key is not None)
        ),
    )


class TemplatePreparationService:
    def __init__(self, cache: AnalysisCache | None = None) -> None:
        self._cache = cache or AnalysisCache()

    async def prepare(
        self,
        project: EngineProject,
        plan: GenerationPlan,
        artifact: PlannedFileArtifact,
        renderer: RendererPort,
    ) -> PreparedTemplateAnalysis:
        renderer_name = artifact.renderer
        if artifact.mode != "rendered" or renderer_name is None:
            raise TemplatePreparationError(
                "generator.template_not_rendered",
                f"artifact {artifact.identity.stable_id!r} is not rendered",
            )

        try:
            provider = await renderer.provider(renderer_name)
            snapshot = build_template_snapshot(project, plan, artifact, provider)
            analysis = await self._cache.analyze(snapshot, renderer)
        except TemplatePreparationError:
            raise
        except Exception as exc:
            # The renderer is an external service. Preserve its cause on the protocol.
            raise TemplatePreparationError(
                "generator.template_analysis_invalid",
                f"Renderer {renderer_name}: {exc}",
            ) from exc
        try:
            envelope = build_invocation_envelope(project, plan, artifact)
            requirements = validate_requirements(analysis.requirements, envelope)
        except ContextRequestError as exc:
            raise TemplatePreparationError(
                exc.code,
                str(exc),
            ) from exc
        except ValueError as exc:
            raise TemplatePreparationError(
                "generator.template_analysis_invalid",
                str(exc),
            ) from exc

        return PreparedTemplateAnalysis(
            artifact=artifact,
            snapshot=snapshot,
            analysis=analysis,
            requirements=requirements,
            envelope=envelope,
        )
