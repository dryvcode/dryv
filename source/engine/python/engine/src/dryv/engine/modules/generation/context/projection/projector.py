from __future__ import annotations

from pydantic import JsonValue

from dryv.engine.contracts.engine import EngineProject
from dryv.engine.contracts.generation.templates import RendererContext
from dryv.engine.modules.generation.context import SUBJECT_CONTEXTS, SubjectContextDefinition
from dryv.engine.modules.generation.planning.models import (
    GenerationPlan,
    PlannedFileArtifact,
    SubjectIdentity,
)
from dryv.engine.modules.generation.templates.paths import ValidatedRequirements

from .behavior import BehaviorProjector
from .experience import ExperienceProjector
from .models import (
    ContextProjectionResult,
    ContextProvenance,
    ProjectedCollection,
    ProjectedField,
    ProjectedObject,
    ProjectedPathEvidence,
    ProjectedValue,
    object_to_json,
)
from .naming import NameProjector
from .planning import PlanningContextProjector
from .requests import RequestedRoot, compile_request_tree
from .semantic import SemanticProjector
from .session import create_projection_session
from .session_error import ContextProjectionError
from .structural import StructuralContextProjector


def _materialized_paths(value: JsonValue, prefix: str = "") -> set[str]:
    if isinstance(value, dict):
        if not value and prefix:
            return {prefix}
        paths: set[str] = set()
        for name, child in value.items():
            child_prefix = f"{prefix}.{name}" if prefix else name
            paths.update(_materialized_paths(child, child_prefix))
        return paths
    if isinstance(value, list):
        collection_prefix = f"{prefix}[]"
        if not value:
            return {collection_prefix}
        item_paths: set[str] = set()
        for item in value:
            item_paths.update(_materialized_paths(item, collection_prefix))
        return item_paths
    return {prefix}


def _provider_for_path(path: str) -> str:
    root = path.split(".", 1)[0].removesuffix("[]")
    if root in {"file", "pack", "unit"}:
        return "planning"
    if root in {"application", "group", "feature"}:
        return "structural"
    if root in {"view", "views", "surface", "surfaces"}:
        return "experience"
    if root in {
        "expression",
        "expressions",
        "policy",
        "policies",
        "failure",
        "failures",
        "event",
        "events",
        "operation",
        "operations",
        "workflow",
        "workflows",
    }:
        return "behavior"
    return "semantic"


def _provenance_for_path(path: str) -> ContextProvenance:
    provider = _provider_for_path(path)
    if provider == "planning":
        return "planning"
    if provider == "structural":
        return "scope-metadata"
    if ".name." in path or path.endswith(".name"):
        return "semantic-derived"
    return "semantic"


def _semantic_refs_for_path(path: str, artifact: PlannedFileArtifact) -> tuple[str, ...]:
    if _provenance_for_path(path) not in {"semantic", "semantic-derived"}:
        return ()
    root = path.split(".", 1)[0].removesuffix("[]")
    refs: list[str] = []
    for subject in artifact.represented_subjects:
        if subject.subject.replace(".", "_").split("_")[-1] in {root, root.removesuffix("s")}:
            refs.append(subject.stable_id)
    if not refs:
        refs = [subject.stable_id for subject in artifact.represented_subjects]
    return tuple(sorted(set(refs)))


def _merge_objects(left: ProjectedObject, right: ProjectedObject) -> ProjectedObject:
    fields: list[ProjectedField] = list(left.fields)
    for incoming in right.fields:
        index = next(
            (position for position, item in enumerate(fields) if item.name == incoming.name),
            None,
        )
        if index is None:
            fields.append(incoming)
            continue
        existing = fields[index]
        if isinstance(existing.value, ProjectedObject) and isinstance(
            incoming.value, ProjectedObject
        ):
            fields[index] = ProjectedField(
                existing.name,
                _merge_objects(existing.value, incoming.value),
            )
            continue
        if existing.value != incoming.value:
            raise ContextProjectionError(
                "context.projection.root_conflict",
                f"projected root {incoming.name!r} produced conflicting values",
            )
    return ProjectedObject(tuple(sorted(fields, key=lambda item: item.name)))


def _wrap_root(segments: tuple[str, ...], value: ProjectedValue) -> ProjectedObject:
    if not segments:
        raise ContextProjectionError(
            "context.projection.root_invalid",
            "context root must contain at least one segment",
        )
    wrapped: ProjectedValue = value
    for segment in reversed(segments):
        wrapped = ProjectedObject((ProjectedField(segment, wrapped),))
    if not isinstance(wrapped, ProjectedObject):
        raise RuntimeError("root wrapping must produce an object")
    return wrapped


class DemandDrivenContextProjector:
    def project(
        self,
        project: EngineProject,
        plan: GenerationPlan,
        artifact: PlannedFileArtifact,
        requirements: ValidatedRequirements,
    ) -> RendererContext:
        return self.project_with_evidence(project, plan, artifact, requirements).context

    def project_with_evidence(
        self,
        project: EngineProject,
        plan: GenerationPlan,
        artifact: PlannedFileArtifact,
        requirements: ValidatedRequirements,
    ) -> ContextProjectionResult:
        session = create_projection_session(project, plan, artifact)
        tree = compile_request_tree(requirements)
        names = NameProjector()
        semantic = SemanticProjector(session, names)
        behavior = BehaviorProjector(session, names, semantic)
        semantic.behavior = behavior
        experience = ExperienceProjector(session, names, behavior)
        planning = PlanningContextProjector(session, names)
        semantic.planning = planning
        structural = StructuralContextProjector(session, names)

        projected = ProjectedObject()
        for root in tree.roots:
            value = self._project_root(
                root,
                artifact,
                semantic,
                behavior,
                experience,
                planning,
                structural,
            )
            projected = _merge_objects(projected, _wrap_root(root.segments, value))
        context = RendererContext(object_to_json(projected))
        requested_paths = tuple(sorted(path.path.canonical for path in requirements.paths))
        materialized_paths = tuple(sorted(_materialized_paths(context.root)))
        requested_roots = {path.root.canonical for path in requirements.paths}
        materialized_roots = {path.split(".", 1)[0] for path in materialized_paths}
        return ContextProjectionResult(
            context=context,
            requested_paths=requested_paths,
            materialized_paths=materialized_paths,
            omitted_roots=tuple(sorted(requested_roots - materialized_roots)),
            evidence=tuple(
                ProjectedPathEvidence(
                    path=path,
                    provider=_provider_for_path(path),
                    provenance=_provenance_for_path(path),
                    semantic_refs=_semantic_refs_for_path(path, artifact),
                )
                for path in materialized_paths
            ),
            cache_hits=session.state.cache_hits,
            cache_misses=session.state.cache_misses,
        )

    def _project_root(
        self,
        request: RequestedRoot,
        artifact: PlannedFileArtifact,
        semantic: SemanticProjector,
        behavior: BehaviorProjector,
        experience: ExperienceProjector,
        planning: PlanningContextProjector,
        structural: StructuralContextProjector,
    ) -> ProjectedValue:
        if request.segments == ("file",):
            return planning.project_file(request)
        if request.segments == ("pack",):
            return planning.project_pack(request)
        if request.segments == ("unit",):
            return planning.project_unit(request)
        if request.segments == ("application",):
            return structural.project_application(request)
        if request.segments == ("group",):
            return structural.project_group(request)
        if request.segments == ("scope",) and artifact.partition is not None:
            return structural.names.project(artifact.partition.key, request)
        if request.segments == ("feature",):
            return structural.project_feature(request)

        subject = self._subject_definition(request)
        identities = tuple(
            item for item in artifact.represented_subjects if item.subject == subject.subject
        )
        if request.segments == subject.singular_root.segments:
            if len(identities) != 1:
                raise ContextProjectionError(
                    "context.projection.subject_ambiguous",
                    (
                        f"singular root {'.'.join(request.segments)!r} requires exactly "
                        f"one represented {subject.subject} subject; found {len(identities)}"
                    ),
                )
            return self._project_subject(
                identities[0],
                request,
                semantic,
                behavior,
                experience,
            )

        if request.segments == subject.plural_root.segments:
            ordered = tuple(sorted(identities, key=lambda item: item.sort_key))
            return ProjectedCollection(
                tuple(
                    self._project_subject(
                        identity,
                        request,
                        semantic,
                        behavior,
                        experience,
                    )
                    for identity in ordered
                )
            )

        raise ContextProjectionError(
            "context.projection.root_invalid",
            f"unsupported projected root {'.'.join(request.segments)!r}",
        )

    def _subject_definition(
        self,
        request: RequestedRoot,
    ) -> SubjectContextDefinition:
        for definition in SUBJECT_CONTEXTS:
            if request.segments in {
                definition.singular_root.segments,
                definition.plural_root.segments,
            }:
                return definition
        raise ContextProjectionError(
            "context.projection.root_invalid",
            f"unknown subject root {'.'.join(request.segments)!r}",
        )

    def _project_subject(
        self,
        identity: SubjectIdentity,
        request: RequestedRoot,
        semantic: SemanticProjector,
        behavior: BehaviorProjector,
        experience: ExperienceProjector,
    ) -> ProjectedObject:
        if identity.subject in {
            "property.primitive",
            "property.enum",
            "property.composite",
            "property.literal",
            "property.union",
            "property.record",
            "property.tuple",
            "property.generic",
            "property.temporal",
            "schema",
        }:
            return semantic.project_subject(identity, request)
        if identity.subject in {
            "expression",
            "policy",
            "failure",
            "event",
            "operation",
            "workflow",
        }:
            return behavior.project_subject(identity, request)
        if identity.subject in {"view", "view.part", "surface"}:
            return experience.project_subject(identity, request)
        raise ContextProjectionError(
            "context.projection.subject_unsupported",
            f"subject {identity.subject!r} has no projector",
        )
