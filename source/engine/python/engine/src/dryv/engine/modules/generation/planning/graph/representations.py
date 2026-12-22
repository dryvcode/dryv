from __future__ import annotations

from dryv.engine.modules.generation.planning.models import (
    PlannedFileArtifact,
    PlannedRepresentation,
    PlanningError,
    RepresentationIndex,
    RepresentationKey,
    TemplateInvocationPlan,
)


def build_representation_index(
    invocations: tuple[TemplateInvocationPlan, ...],
    artifacts: tuple[PlannedFileArtifact, ...],
) -> RepresentationIndex:
    files_by_invocation: dict[str, list[PlannedFileArtifact]] = {}
    for artifact in artifacts:
        if artifact.invocation is None:
            continue
        files_by_invocation.setdefault(artifact.invocation.stable_id, []).append(artifact)

    entries: list[PlannedRepresentation] = []
    seen: set[RepresentationKey] = set()

    for invocation in sorted(
        invocations,
        key=lambda item: (
            item.pack,
            item.template_key,
            item.identity.partition,
        ),
    ):
        files = tuple(
            sorted(
                files_by_invocation.get(invocation.identity.stable_id, []),
                key=lambda item: item.sort_key,
            )
        )
        members = dict(invocation.output.members)
        for subject in invocation.represented_subjects:
            key = RepresentationKey(
                pack=invocation.pack,
                template=invocation.template_key,
                subject=subject,
            )
            if key in seen:
                raise PlanningError(
                    "planner.representation.duplicate",
                    (
                        f"template {invocation.template_key!r} produced more than one "
                        f"representation entry for {subject.stable_id!r}"
                    ),
                )
            seen.add(key)
            entries.append(
                PlannedRepresentation(
                    key=key,
                    invocation=invocation.identity,
                    files=tuple(item.identity for item in files),
                    symbols=(
                        (members[subject], *invocation.output.symbols)
                        if members
                        else invocation.output.symbols
                    ),
                )
            )

    return RepresentationIndex(
        entries=tuple(
            sorted(
                entries,
                key=lambda item: (
                    item.key.pack,
                    item.key.template,
                    item.key.subject.sort_key,
                    item.invocation.stable_id,
                ),
            )
        )
    )
