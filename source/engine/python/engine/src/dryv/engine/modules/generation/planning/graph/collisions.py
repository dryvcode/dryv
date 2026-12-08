from __future__ import annotations

import unicodedata

from dryv.engine.modules.generation.planning.models import (
    FileIdentity,
    PlannedFileArtifact,
    PlanningError,
)


def _origin(artifact: PlannedFileArtifact) -> str:
    owner = artifact.template_key or f"global:{artifact.provenance.source_path}"
    return f"pack={artifact.pack!r}, template={owner!r}, source={artifact.source_path!r}"


def validate_artifact_collisions(
    artifacts: tuple[PlannedFileArtifact, ...],
) -> None:
    identities: dict[FileIdentity, PlannedFileArtifact] = {}
    exact: dict[str, PlannedFileArtifact] = {}
    portable: dict[str, PlannedFileArtifact] = {}

    for artifact in sorted(artifacts, key=lambda item: item.sort_key):
        previous_identity = identities.get(artifact.identity)
        if previous_identity is not None:
            raise PlanningError(
                "planner.artifact.identity_collision",
                (
                    f"planned file identity {artifact.identity.stable_id!r} is produced twice: "
                    f"{_origin(previous_identity)} and {_origin(artifact)}"
                ),
            )
        identities[artifact.identity] = artifact

        previous_exact = exact.get(artifact.workspace_path)
        if previous_exact is not None:
            raise PlanningError(
                "planner.path.collision",
                (
                    f"planned output path {artifact.workspace_path!r} collides between "
                    f"{_origin(previous_exact)} and {_origin(artifact)}"
                ),
            )
        exact[artifact.workspace_path] = artifact

        portability_key = unicodedata.normalize(
            "NFC",
            artifact.workspace_path,
        ).casefold()
        previous_portable = portable.get(portability_key)
        if (
            previous_portable is not None
            and previous_portable.workspace_path != artifact.workspace_path
        ):
            raise PlanningError(
                "planner.path.portability_collision",
                (
                    f"portable output paths {previous_portable.workspace_path!r} and "
                    f"{artifact.workspace_path!r} are equivalent across case-insensitive "
                    f"filesystems: {_origin(previous_portable)} and {_origin(artifact)}"
                ),
            )
        portable[portability_key] = artifact
