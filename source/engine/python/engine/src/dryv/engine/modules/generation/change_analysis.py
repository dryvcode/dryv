from __future__ import annotations

import hashlib
from collections.abc import Iterable

from dryv.engine.contracts.engine import (
    ArtifactGenerationTrace,
    ChangeAnalysis,
    ChangeCause,
    GeneratedEffect,
    GeneratedEffectKind,
    GenerationEvidence,
    GenerationTrace,
    PlannedArtifact,
)


def _id(prefix: str, *parts: str) -> str:
    content = "\0".join(parts).encode("utf-8")
    return f"{prefix}:{hashlib.sha256(content).hexdigest()[:24]}"


def _artifact_by_id(trace: GenerationTrace) -> dict[str, ArtifactGenerationTrace]:
    return {item.artifact: item for item in trace.artifacts}


def _planned_by_id(evidence: GenerationEvidence | None) -> dict[str, PlannedArtifact]:
    if evidence is None:
        return {}
    return {item.id: item for item in evidence.artifacts}


def _determinants(artifact: ArtifactGenerationTrace) -> dict[tuple[str, str], str]:
    return {(item.kind, item.subject): item.digest for item in artifact.determinants}


def _semantic_records(trace: GenerationTrace) -> dict[tuple[str | None, str], str]:
    return {(item.source, item.ref): item.digest for item in trace.semantic_records}


def _artifacts_for_semantic_ref(
    trace: GenerationTrace, ref: str, source: str | None = None
) -> tuple[str, ...]:
    affected: set[str] = set()
    for artifact in trace.artifacts:
        if artifact.source != source:
            continue
        for context in artifact.context:
            if ref in context.semantic_refs:
                affected.add(artifact.artifact)
    return tuple(sorted(affected))


def _changed_subjects(
    previous: dict[tuple[str, str], str],
    current: dict[tuple[str, str], str],
) -> Iterable[tuple[tuple[str, str], str | None, str | None]]:
    for key in sorted(set(previous) | set(current)):
        previous_digest = previous.get(key)
        current_digest = current.get(key)
        if previous_digest != current_digest:
            yield key, previous_digest, current_digest


def analyze_generation_change(
    previous: GenerationTrace,
    current: GenerationTrace,
    previous_evidence: GenerationEvidence | None = None,
    current_evidence: GenerationEvidence | None = None,
) -> ChangeAnalysis:
    """Compare two generation traces and report only evidence-backed causes/effects."""

    causes: dict[str, ChangeCause] = {}
    artifact_causes: dict[str, set[str]] = {}

    previous_records = _semantic_records(previous)
    current_records = _semantic_records(current)
    for source, ref in sorted(
        set(previous_records) | set(current_records), key=lambda item: (item[0] or "", item[1])
    ):
        previous_digest = previous_records.get((source, ref))
        current_digest = current_records.get((source, ref))
        if previous_digest == current_digest:
            continue
        affected = tuple(
            sorted(
                set(_artifacts_for_semantic_ref(current, ref, source))
                | set(_artifacts_for_semantic_ref(previous, ref, source))
            )
        )
        cause_id = _id("cause", "semantic-record", source or "", ref)
        causes[cause_id] = ChangeCause(
            id=cause_id,
            kind="semantic-record",
            subject=ref if source is None else f"{source}:{ref}",
            previous_digest=previous_digest,
            current_digest=current_digest,
            affected_artifacts=list(affected),
        )
        for artifact in affected:
            artifact_causes.setdefault(artifact, set()).add(cause_id)

    previous_artifacts = _artifact_by_id(previous)
    current_artifacts = _artifact_by_id(current)
    previous_planned = _planned_by_id(previous_evidence)
    current_planned = _planned_by_id(current_evidence)
    for artifact_id in sorted(set(previous_artifacts) | set(current_artifacts)):
        previous_artifact = previous_artifacts.get(artifact_id)
        current_artifact = current_artifacts.get(artifact_id)
        if previous_artifact is None or current_artifact is None:
            continue
        for (kind, subject), previous_digest, current_digest in _changed_subjects(
            _determinants(previous_artifact),
            _determinants(current_artifact),
        ):
            cause_id = _id("cause", kind, subject, artifact_id)
            causes[cause_id] = ChangeCause(
                id=cause_id,
                kind=kind,  # type: ignore[arg-type]
                subject=subject,
                previous_digest=previous_digest,
                current_digest=current_digest,
                affected_artifacts=[artifact_id],
            )
            artifact_causes.setdefault(artifact_id, set()).add(cause_id)

    effects: list[GeneratedEffect] = []
    for artifact_id in sorted(set(previous_artifacts) | set(current_artifacts)):
        previous_artifact = previous_artifacts.get(artifact_id)
        current_artifact = current_artifacts.get(artifact_id)
        if previous_artifact is None and current_artifact is not None:
            effects.append(
                GeneratedEffect(
                    id=_id("effect", "introduced", artifact_id),
                    kind="artifact-introduced",
                    artifact=artifact_id,
                    current_path=current_artifact.path,
                    causes=sorted(artifact_causes.get(artifact_id, set())),
                )
            )
            continue
        if current_artifact is None and previous_artifact is not None:
            effects.append(
                GeneratedEffect(
                    id=_id("effect", "removed", artifact_id),
                    kind="artifact-removed",
                    artifact=artifact_id,
                    previous_path=previous_artifact.path,
                    causes=sorted(artifact_causes.get(artifact_id, set())),
                )
            )
            continue
        if previous_artifact is None or current_artifact is None:
            continue
        effect_kind: GeneratedEffectKind = (
            "path-changed"
            if previous_artifact.path != current_artifact.path
            else "artifact-changed"
        )
        if previous_artifact.path != current_artifact.path or artifact_id in artifact_causes:
            effects.append(
                GeneratedEffect(
                    id=_id("effect", effect_kind, artifact_id),
                    kind=effect_kind,
                    artifact=artifact_id,
                    previous_path=previous_artifact.path,
                    current_path=current_artifact.path,
                    causes=sorted(artifact_causes.get(artifact_id, set())),
                )
            )
        previous_plan = previous_planned.get(artifact_id)
        current_plan = current_planned.get(artifact_id)
        if previous_plan is None or current_plan is None:
            continue
        graph_checks: tuple[tuple[GeneratedEffectKind, object, object], ...] = (
            ("symbol-changed", previous_plan.symbols, current_plan.symbols),
            (
                "generated-dependency-changed",
                previous_plan.dependencies,
                current_plan.dependencies,
            ),
            ("export-changed", previous_plan.exports, current_plan.exports),
        )
        for graph_kind, previous_value, current_value in graph_checks:
            if previous_value == current_value:
                continue
            effects.append(
                GeneratedEffect(
                    id=_id("effect", graph_kind, artifact_id),
                    kind=graph_kind,
                    artifact=artifact_id,
                    previous_path=previous_artifact.path,
                    current_path=current_artifact.path,
                    causes=sorted(artifact_causes.get(artifact_id, set())),
                )
            )
            if graph_kind != "generated-dependency-changed":
                continue
            for dependent in sorted(
                item.id
                for item in current_planned.values()
                if any(dependency.path == current_plan.path for dependency in item.dependencies)
            ):
                previous_dependent = previous_artifacts.get(dependent)
                current_dependent = current_artifacts.get(dependent)
                effects.append(
                    GeneratedEffect(
                        id=_id("effect", "generated-dependent-affected", dependent, artifact_id),
                        kind="generated-dependent-affected",
                        artifact=dependent,
                        previous_path=previous_dependent.path
                        if previous_dependent is not None
                        else None,
                        current_path=current_dependent.path
                        if current_dependent is not None
                        else None,
                        causes=sorted(artifact_causes.get(artifact_id, set())),
                    )
                )

    return ChangeAnalysis(
        causes=sorted(causes.values(), key=lambda item: item.id),
        effects=sorted(effects, key=lambda item: item.id),
    )
