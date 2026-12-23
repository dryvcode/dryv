from __future__ import annotations

import hashlib
import json
from time import perf_counter

from dryv.engine.contracts.engine import (
    ArtifactGenerationTrace,
    AuthoringSourceProvenance,
    BinaryFile,
    ContextValueTrace,
    DeterminantFingerprint,
    Diagnostic,
    EngineProject,
    GenerationMetric,
    GenerationTrace,
    GenerationTraceNode,
    ReplayDigest,
    SemanticRecordFingerprint,
    TextFile,
    TracePhase,
    TraceReference,
)
from dryv.engine.contracts.generation.templates import ContextRequirementSet, TemplateSnapshot
from dryv.engine.contracts.generation.usage import DryvUsage, IRSource
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.context.projection import ContextProjectionResult
from dryv.engine.modules.generation.fingerprints import semantic_record_fingerprints
from dryv.engine.modules.generation.memo import ObjectMemo
from dryv.engine.modules.generation.planning.models import GenerationPlan, PlannedFileArtifact
from dryv.engine.modules.generation.templates import PreparedTemplateAnalysis
from dryv.engine.modules.semantic.loading import load_project_entrypoint, load_workspace_document
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.work_counters import DIGEST_COMPUTE, count, current_counts


def _digest_bytes(value: bytes) -> str:
    count(DIGEST_COMPUTE)
    return f"sha256:{hashlib.sha256(value).hexdigest()}"


def _digest_value(value: object) -> str:
    content = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return _digest_bytes(content.encode("utf-8"))


class GenerationTraceRecorder:
    """Collect bounded, value-redacted generation evidence."""

    def __init__(self, project: EngineProject, plan: GenerationPlan) -> None:
        self._deliveries = plan.deliveries
        self._application_by_pack: dict[str, str] = {}
        self._started = perf_counter()
        self._nodes: list[GenerationTraceNode] = []
        self._artifacts: list[ArtifactGenerationTrace] = []
        self._replay: list[ReplayDigest] = []
        self._metrics: list[GenerationMetric] = []
        self._semantic_records: list[SemanticRecordFingerprint] = []
        self._authoring_provenance: list[AuthoringSourceProvenance] = []
        self._node_keys: set[str] = set()
        self._pack_digests: dict[str, str] = {}
        self._source_by_pack: dict[str, str] = {}
        self._add_node("semantic", "runtime-ir", reason="validated canonical Runtime IR")
        self._add_node("selection", "pack-activations", reason="usage-selected packs")
        self._add_node("planning", "generation-plan", reason="deterministic artifact graph")
        self._replay.append(
            ReplayDigest(
                kind="plan",
                subject="generation-plan",
                digest=_digest_value(
                    [
                        item.model_dump(mode="json", by_alias=True)
                        for item in plan.public_artifacts()
                    ]
                ),
            )
        )
        usage = load_project_entrypoint(project)
        if isinstance(usage, DryvUsage):
            self._application_by_pack = {
                pack.name: app.application.ref
                for app in usage.applications.values()
                for pack in app.packs
            }
            self._source_by_pack = {
                name: usage.pack_authoring_source_name(activation)
                for name, activation in usage.packs.items()
            }
            for source_name, usage_source in usage.referenced_authoring_sources().items():
                if not isinstance(usage_source, IRSource):
                    continue
                ir = load_workspace_document(project.workspace, usage_source.path)
                if not isinstance(ir, DryvIR):
                    continue
                self._replay.append(
                    ReplayDigest(
                        kind="semantic",
                        subject=ir.key,
                        digest=semantic_ir_digest(ir),
                    )
                )
                self._semantic_records.extend(semantic_record_fingerprints(ir, source_name))
            for record in self._semantic_records:
                location = project.authoring_locations.get(record.source or "", {}).get(record.ref)
                self._authoring_provenance.append(
                    AuthoringSourceProvenance(
                        ref=record.ref,
                        location=location,
                        available=location is not None,
                    )
                )
        for pack in plan.packs:
            resources: list[tuple[str, str]] = []
            boundary = pack.pack_root.rstrip("/") + "/"
            for resource in project.workspace.files:
                if not resource.path.startswith(boundary):
                    continue
                content = (
                    resource.content.encode("utf-8")
                    if isinstance(resource, TextFile)
                    else resource.content
                )
                if isinstance(resource, (TextFile, BinaryFile)):
                    resources.append((resource.path, _digest_bytes(content)))
            digest = _digest_value(sorted(resources))
            self._pack_digests[pack.activation] = digest
            self._replay.append(ReplayDigest(kind="pack", subject=pack.activation, digest=digest))
        self._metrics.extend(
            [
                GenerationMetric(
                    name="workspace.files", value=len(project.workspace.files), unit="count"
                ),
                GenerationMetric(name="plan.artifacts", value=len(plan.artifacts), unit="count"),
                GenerationMetric(
                    name="plan.invocations", value=len(plan.invocations), unit="count"
                ),
            ]
        )

    def _add_node(
        self,
        phase: TracePhase,
        subject: str,
        *,
        references: tuple[str, ...] = (),
        reason: str | None = None,
    ) -> str:
        key = _digest_value([phase, subject, references, reason])
        node_id = f"trace:{key.removeprefix('sha256:')[:24]}"
        if node_id not in self._node_keys:
            self._node_keys.add(node_id)
            self._nodes.append(
                GenerationTraceNode(
                    id=node_id,
                    phase=phase,
                    subject=subject,
                    references=list(references),
                    reason=reason,
                )
            )
        return node_id

    def record_raw(
        self, artifact: PlannedFileArtifact, content: str | bytes
    ) -> list[TraceReference]:
        planning = self._add_node(
            "planning", artifact.identity.stable_id, reason="planned raw resource"
        )
        write = self._add_node(
            "write", artifact.workspace_path, references=(planning,), reason="copied pack resource"
        )
        self._record_rendered_digest(artifact, content)
        self._artifacts.append(
            ArtifactGenerationTrace(
                artifact=artifact.identity.stable_id,
                source=self._source_by_pack.get(artifact.pack),
                path=artifact.workspace_path,
                node_ids=[planning, write],
                determinants=[
                    *self._base_determinants(artifact),
                    DeterminantFingerprint(
                        kind="rendered",
                        subject=artifact.identity.stable_id,
                        digest=_content_digest(content),
                    ),
                ],
            )
        )
        return [
            TraceReference(kind="trace-node", id=planning),
            TraceReference(kind="trace-node", id=write),
        ]

    def record_rendered(
        self,
        artifact: PlannedFileArtifact,
        prepared: PreparedTemplateAnalysis,
        projection: ContextProjectionResult,
        content: str,
    ) -> list[TraceReference]:
        planning = self._add_node(
            "planning", artifact.identity.stable_id, reason="planned rendered artifact"
        )
        analysis = self._add_node(
            "analysis",
            prepared.snapshot.root,
            references=(planning,),
            reason="analyzed immutable template closure",
        )
        context = self._add_node(
            "context",
            artifact.identity.stable_id,
            references=(analysis,),
            reason="materialized requested context paths only",
        )
        render = self._add_node(
            "render",
            artifact.workspace_path,
            references=(context,),
            reason="strict hermetic renderer output",
        )
        write = self._add_node(
            "write", artifact.workspace_path, references=(render,), reason="generated text artifact"
        )
        node_ids = [planning, analysis, context, render, write]
        self._artifacts.append(
            ArtifactGenerationTrace(
                artifact=artifact.identity.stable_id,
                source=self._source_by_pack.get(artifact.pack),
                path=artifact.workspace_path,
                node_ids=node_ids,
                requested_paths=list(projection.requested_paths),
                materialized_paths=list(projection.materialized_paths),
                unmaterialized_paths=sorted(
                    set(projection.requested_paths) - set(projection.materialized_paths)
                ),
                context=[
                    ContextValueTrace(
                        path=item.path,
                        provider=item.provider,
                        provenance=item.provenance,
                        semantic_refs=list(item.semantic_refs),
                    )
                    for item in projection.evidence
                ],
                determinants=self._base_determinants(artifact)
                + template_determinants(
                    prepared.artifact.identity.stable_id,
                    prepared.snapshot,
                    prepared.analysis.requirements,
                )
                + [
                    DeterminantFingerprint(
                        kind="context",
                        subject=artifact.identity.stable_id,
                        digest=projection.context_digest(),
                    ),
                    DeterminantFingerprint(
                        kind="rendered",
                        subject=artifact.identity.stable_id,
                        digest=_content_digest(content),
                    ),
                ],
            )
        )
        self._replay.extend(
            [
                ReplayDigest(
                    kind="template-closure",
                    subject=artifact.identity.stable_id,
                    digest=prepared.snapshot.identity.digest,
                ),
                ReplayDigest(
                    kind="requirements",
                    subject=artifact.identity.stable_id,
                    digest=_requirements_digest(prepared.analysis.requirements),
                ),
                ReplayDigest(
                    kind="context",
                    subject=artifact.identity.stable_id,
                    digest=projection.context_digest(),
                ),
            ]
        )
        self._record_rendered_digest(artifact, content)
        self._metrics.extend(
            [
                GenerationMetric(
                    name="context.requested_paths",
                    value=len(projection.requested_paths),
                    unit="count",
                    artifact=artifact.identity.stable_id,
                ),
                GenerationMetric(
                    name="context.materialized_paths",
                    value=len(projection.materialized_paths),
                    unit="count",
                    artifact=artifact.identity.stable_id,
                ),
                GenerationMetric(
                    name="context.cache_hits",
                    value=projection.cache_hits,
                    unit="count",
                    artifact=artifact.identity.stable_id,
                ),
                GenerationMetric(
                    name="context.cache_misses",
                    value=projection.cache_misses,
                    unit="count",
                    artifact=artifact.identity.stable_id,
                ),
                GenerationMetric(
                    name="context.bytes",
                    value=len(projection.context.model_dump_json().encode("utf-8")),
                    unit="bytes",
                    artifact=artifact.identity.stable_id,
                ),
            ]
        )
        references = [TraceReference(kind="trace-node", id=node_id) for node_id in node_ids]
        if artifact.ownership == "scaffold":
            subjects = {subject.ref for subject in artifact.represented_subjects}
            for delivery in self._deliveries:
                if delivery.source != self._source_by_pack.get(
                    artifact.pack
                ) or delivery.application != self._application_by_pack.get(artifact.pack):
                    continue
                for row in delivery.responsibilities:
                    if row.operation in subjects:
                        references.append(
                            TraceReference(kind="responsibility", id=row.id, reason=row.contract)
                        )
                        references.extend(
                            TraceReference(
                                kind="contract-fact", id=f"{row.id}/{fact.ref}", reason=fact.digest
                            )
                            for fact in row.facts
                        )
        return references

    def diagnostic(self, diagnostic: Diagnostic) -> None:
        self._add_node(
            "diagnostic",
            diagnostic.code,
            reason=f"{diagnostic.source}:{diagnostic.severity}",
        )

    def phase_duration(self, phase: TracePhase, artifact: str, milliseconds: float) -> None:
        self._metrics.append(
            GenerationMetric(
                name=f"phase.{phase}",
                value=max(0.0, milliseconds),
                unit="milliseconds",
                artifact=artifact,
            )
        )

    def render_cache(self, artifact: str, *, hit: bool) -> None:
        self._metrics.append(
            GenerationMetric(
                name="render.cache_hits" if hit else "render.cache_misses",
                value=1,
                unit="count",
                artifact=artifact,
            )
        )

    def stage_duration(self, stage: str, milliseconds: float) -> None:
        """Wall time of one whole-generation stage (validate, plan, render)."""
        self._metrics.append(
            GenerationMetric(
                name=f"stage.{stage}", value=max(0.0, milliseconds), unit="milliseconds"
            )
        )

    def finish(self) -> GenerationTrace:
        elapsed = max(0.0, (perf_counter() - self._started) * 1000)
        metrics = [
            *self._metrics,
            GenerationMetric(name="generation.elapsed", value=elapsed, unit="milliseconds"),
            # How often counted work ran so far in this generation (see work_counters), so a repeat of the
            # same work shows up in the trace instead of only in a profile.
            *(
                GenerationMetric(name=f"work.{name}", value=value, unit="count")
                for name, value in current_counts().items()
            ),
        ]
        return GenerationTrace(
            nodes=sorted(self._nodes, key=lambda item: (item.phase, item.subject, item.id)),
            artifacts=sorted(self._artifacts, key=lambda item: (item.path, item.artifact)),
            semantic_records=sorted(self._semantic_records, key=lambda item: (item.kind, item.ref)),
            authoring_provenance=sorted(self._authoring_provenance, key=lambda item: item.ref),
            replay=sorted(self._replay, key=lambda item: (item.kind, item.subject)),
            metrics=metrics,
        )

    def _record_rendered_digest(self, artifact: PlannedFileArtifact, content: str | bytes) -> None:
        self._replay.append(
            ReplayDigest(
                kind="rendered",
                subject=artifact.identity.stable_id,
                digest=_content_digest(content),
            )
        )

    def _base_determinants(self, artifact: PlannedFileArtifact) -> list[DeterminantFingerprint]:
        pack_digest = self._pack_digests.get(artifact.pack, _digest_value([]))
        return [
            DeterminantFingerprint(
                kind="pack",
                subject=artifact.pack,
                digest=pack_digest,
            ),
            DeterminantFingerprint(
                kind="usage",
                subject=artifact.identity.stable_id,
                digest=_digest_value(
                    {
                        "pack": artifact.pack,
                        "packKey": artifact.pack_key,
                        "packPath": artifact.pack_path,
                    }
                ),
            ),
            DeterminantFingerprint(
                kind="capability-binding",
                subject=artifact.identity.stable_id,
                digest=_digest_value(
                    {
                        "mode": artifact.mode,
                        "renderer": artifact.renderer,
                        "rendererExtension": artifact.provenance.renderer_extension,
                    }
                ),
            ),
            DeterminantFingerprint(
                kind="planning",
                subject=artifact.identity.stable_id,
                digest=_digest_value(artifact.to_public().model_dump(mode="json", by_alias=True)),
            ),
        ]


def _content_digest(content: str | bytes) -> str:
    encoded = content.encode("utf-8") if isinstance(content, str) else content
    return _digest_bytes(encoded)


def _snapshot_digests(snapshot: TemplateSnapshot) -> tuple[str, str, str]:
    return (
        _digest_value(
            {
                "root": snapshot.root,
                "resources": [
                    {"source": item.source, "digest": item.digest} for item in snapshot.resources
                ],
            }
        ),
        _digest_value(snapshot.provider.model_dump(mode="json", by_alias=True)),
        _digest_value(snapshot.configuration.model_dump(mode="json", by_alias=True)),
    )


_snapshot_digests_memo = ObjectMemo(_snapshot_digests)


def template_determinants(
    artifact_id: str,
    snapshot: TemplateSnapshot,
    requirements: ContextRequirementSet,
) -> list[DeterminantFingerprint]:
    resources, provider, configuration = _snapshot_digests_memo(snapshot)
    return [
        DeterminantFingerprint(kind="template-resource", subject=artifact_id, digest=resources),
        DeterminantFingerprint(kind="renderer-provider", subject=artifact_id, digest=provider),
        DeterminantFingerprint(
            kind="renderer-configuration", subject=artifact_id, digest=configuration
        ),
        DeterminantFingerprint(
            kind="requirements",
            subject=artifact_id,
            digest=requirements_digest(requirements),
        ),
    ]


def _requirements_digest(requirements: ContextRequirementSet) -> str:
    return _digest_value(requirements.model_dump(mode="json", by_alias=True))


requirements_digest = ObjectMemo(_requirements_digest)
