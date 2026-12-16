from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from dryv.engine.contracts.engine import EngineProject
from dryv.engine.contracts.generation.packs import DryvPack
from dryv.engine.contracts.generation.usage import DryvUsage, IRSource
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.planning.models import (
    GenerationPlan,
    PlannedFileArtifact,
    PlannedPack,
)
from dryv.engine.modules.generation.planning.selection import (
    SemanticIndexes,
    build_semantic_indexes,
)
from dryv.engine.modules.semantic.loading import load_project_entrypoint, load_workspace_document
from dryv.engine.modules.semantic.operation_bases import resolve_operation_bases
from dryv.engine.modules.semantic.scope_bases import resolve_scope_bases

from .cross_artifact_cache import ProjectionCache
from .session_error import ContextProjectionError
from .state import ProjectionState


@dataclass(frozen=True, slots=True)
class ProjectionSession:
    project: EngineProject
    usage: DryvUsage
    ir: DryvIR
    plan: GenerationPlan
    artifact: PlannedFileArtifact
    pack: PlannedPack
    pack_document: DryvPack
    semantic: SemanticIndexes
    state: ProjectionState
    shared_projections: ProjectionCache = field(default_factory=ProjectionCache)
    """Schema projections shared by the artifacts of one generation."""
    symbol_counts: dict[str, Counter[str]] = field(default_factory=dict)
    local_names: dict[tuple[str, str], Counter[str]] = field(default_factory=dict)
    """Subjects per local name, for each pack activation and template."""


def _planned_pack(plan: GenerationPlan, artifact: PlannedFileArtifact) -> PlannedPack:
    pack = next((item for item in plan.packs if item.activation == artifact.pack), None)
    if pack is None:
        raise ContextProjectionError(
            "context.projection.pack_missing",
            f"planned pack {artifact.pack!r} is unavailable",
        )
    return pack


@dataclass(slots=True)
class _SharedInputs:
    """What every artifact of one generation projects from: loaded and indexed once."""

    project: EngineProject
    plan: GenerationPlan
    usage: DryvUsage
    ir: dict[str, DryvIR]
    """Canonical Runtime IR per referenced authoring source name."""
    semantic: dict[str, SemanticIndexes]
    pack_documents: dict[str, DryvPack]
    projections: ProjectionCache = field(default_factory=ProjectionCache)
    symbol_counts: dict[str, Counter[str]] = field(default_factory=dict)
    local_names: dict[tuple[str, str], Counter[str]] = field(default_factory=dict)


# The last generation's inputs. Keyed by object identity: a new project or plan reloads.
_shared: _SharedInputs | None = None


def _shared_inputs(project: EngineProject, plan: GenerationPlan) -> _SharedInputs:
    global _shared
    cached = _shared
    if cached is not None and cached.project is project and cached.plan is plan:
        return cached

    usage = load_project_entrypoint(project)
    if not isinstance(usage, DryvUsage):
        raise ContextProjectionError(
            "context.projection.source_invalid",
            "context projection requires materialized canonical Runtime IR",
        )

    ir_by_source: dict[str, DryvIR] = {}
    semantic_by_source: dict[str, SemanticIndexes] = {}
    for source_name, usage_source in usage.referenced_authoring_sources().items():
        if not isinstance(usage_source, IRSource):
            raise ContextProjectionError(
                "context.projection.source_invalid",
                "context projection requires materialized canonical Runtime IR",
            )
        ir = load_workspace_document(project.workspace, usage_source.path)
        if not isinstance(ir, DryvIR):
            raise ContextProjectionError(
                "context.projection.ir_invalid",
                "usage source does not resolve to canonical Runtime IR",
            )
        ir = resolve_scope_bases(resolve_operation_bases(ir))
        ir_by_source[source_name] = ir
        semantic_by_source[source_name] = build_semantic_indexes(ir)

    _shared = _SharedInputs(
        project=project,
        plan=plan,
        usage=usage,
        ir=ir_by_source,
        semantic=semantic_by_source,
        pack_documents={},
    )
    return _shared


def _pack_document(shared: _SharedInputs, pack: PlannedPack) -> DryvPack:
    manifest_path = f"{pack.pack_root.rstrip('/')}/dryv.pack.yaml"
    document = shared.pack_documents.get(manifest_path)
    if document is not None:
        return document
    loaded = load_workspace_document(shared.project.workspace, manifest_path)
    if not isinstance(loaded, DryvPack):
        raise ContextProjectionError(
            "context.projection.pack_invalid",
            f"{manifest_path!r} does not resolve to a Dryv pack",
        )
    shared.pack_documents[manifest_path] = loaded
    return loaded


def create_projection_session(
    project: EngineProject,
    plan: GenerationPlan,
    artifact: PlannedFileArtifact,
) -> ProjectionSession:
    shared = _shared_inputs(project, plan)
    pack = _planned_pack(plan, artifact)
    activation = shared.usage.packs.get(pack.activation)
    if activation is None:
        raise ContextProjectionError(
            "context.projection.pack_missing",
            f"pack activation {pack.activation!r} is unavailable in the usage document",
        )
    source_name = shared.usage.pack_authoring_source_name(activation)
    return ProjectionSession(
        project=project,
        usage=shared.usage,
        ir=shared.ir[source_name],
        plan=plan,
        artifact=artifact,
        pack=pack,
        pack_document=_pack_document(shared, pack),
        semantic=shared.semantic[source_name],
        state=ProjectionState(),
        shared_projections=shared.projections,
        local_names=shared.local_names,
        symbol_counts=shared.symbol_counts,
    )
