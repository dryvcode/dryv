from __future__ import annotations

from dryv.engine.modules.generation.planning.models import (
    FileIdentity,
    GenerationPlan,
    InvocationIdentity,
    PlannedFileArtifact,
    TemplateInvocationPlan,
)

_cache: (
    tuple[
        GenerationPlan,
        dict[FileIdentity, PlannedFileArtifact],
        dict[InvocationIdentity, TemplateInvocationPlan],
    ]
    | None
) = None


def _indexes(
    plan: GenerationPlan,
) -> tuple[
    dict[FileIdentity, PlannedFileArtifact], dict[InvocationIdentity, TemplateInvocationPlan]
]:
    """Identity indexes of one plan, built once while that plan is in use.

    Every rendered artifact looks up its own invocation and the artifacts it depends on, so scanning the
    plan's tuples for each lookup made planning cost grow with the square of the artifact count. The first
    entry for an identity wins, as it did when scanning.
    """
    global _cache
    cached = _cache
    if cached is None or cached[0] is not plan:
        artifacts: dict[FileIdentity, PlannedFileArtifact] = {}
        for artifact in plan.artifacts:
            artifacts.setdefault(artifact.identity, artifact)
        invocations: dict[InvocationIdentity, TemplateInvocationPlan] = {}
        for invocation in plan.invocations:
            invocations.setdefault(invocation.identity, invocation)
        cached = (plan, artifacts, invocations)
        _cache = cached
    return cached[1], cached[2]


def artifact_by_identity(
    plan: GenerationPlan, identity: FileIdentity
) -> PlannedFileArtifact | None:
    return _indexes(plan)[0].get(identity)


def invocation_by_identity(
    plan: GenerationPlan, identity: InvocationIdentity
) -> TemplateInvocationPlan | None:
    return _indexes(plan)[1].get(identity)
