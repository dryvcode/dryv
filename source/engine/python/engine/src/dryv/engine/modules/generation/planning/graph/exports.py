from __future__ import annotations

from dryv.engine.contracts.engine import Diagnostic
from dryv.engine.contracts.generation.packs import (
    DryvPack,
    ExportTemplateDefinition,
    GlobalTemplateDefinition,
    SelectionTemplateDefinition,
)
from dryv.engine.modules.generation.packs import PackDiscoveryResult
from dryv.engine.modules.generation.planning.models import (
    DestinationRoots,
    ExportEdge,
    ExportPartition,
    FileIdentity,
    InvocationIdentity,
    InvocationOwnershipEdge,
    InvocationProvenance,
    PartitionAxis,
    PlannedFileArtifact,
    PlanningError,
    SubjectIdentity,
    TemplateInvocationPlan,
    warning,
)
from dryv.engine.modules.generation.planning.resolution.expressions import resolve_output
from dryv.engine.modules.generation.planning.selection import SemanticIndexes

from .files import expand_planned_files
from .invocations import template_source_boundaries


def _scope_axis(pack: DryvPack, template: SelectionTemplateDefinition) -> PartitionAxis:
    selection = pack.selections[template.selection.key]
    if selection.scope == "each":
        return PartitionAxis(kind="subject", subject=selection.subject)
    if selection.scope == "all":
        return PartitionAxis(kind="all")
    if selection.scope == "collects.feature":
        return PartitionAxis(kind="feature")
    if selection.scope == "collects.scope":
        return PartitionAxis(kind="scope")
    if selection.scope == "collects.group":
        return PartitionAxis(kind="group")
    raise PlanningError(
        "planner.export.axis_unsupported",
        f"unsupported selection scope {selection.scope!r}",
    )


def template_partition_axis(
    pack: DryvPack,
    template_key: str,
    *,
    cache: dict[str, PartitionAxis] | None = None,
    visiting: tuple[str, ...] = (),
) -> PartitionAxis:
    resolved = cache if cache is not None else {}
    cached = resolved.get(template_key)
    if cached is not None:
        return cached
    if template_key in visiting:
        cycle = " -> ".join((*visiting, template_key))
        raise PlanningError(
            "planner.export.cycle",
            f"export template cycle detected: {cycle}",
        )

    template = pack.templates[template_key]
    if isinstance(template, SelectionTemplateDefinition):
        axis = _scope_axis(pack, template)
    elif isinstance(template, GlobalTemplateDefinition):
        axis = PartitionAxis(kind="global")
    elif isinstance(template, ExportTemplateDefinition):
        if template.barrel == "all":
            axis = PartitionAxis(kind="all")
        else:
            producer_axes = [
                template_partition_axis(
                    pack,
                    reference.ref.key,
                    cache=resolved,
                    visiting=(*visiting, template_key),
                )
                for reference in template.exports
            ]
            first = producer_axes[0]
            if all(item == first for item in producer_axes):
                axis = first
            elif all(item.kind in {"all", "global"} for item in producer_axes):
                axis = PartitionAxis(kind="global")
            else:
                rendered = ", ".join(item.stable_id for item in producer_axes)
                raise PlanningError(
                    "planner.export.axis_incompatible",
                    (
                        f"template {template_key!r} uses barrel: each with incompatible "
                        f"producer axes: {rendered}"
                    ),
                )
    else:
        raise AssertionError(f"unhandled template definition for {template_key!r}")

    resolved[template_key] = axis
    return axis


def export_template_order(pack: DryvPack) -> tuple[str, ...]:
    ordered: list[str] = []
    complete: set[str] = set()
    visiting: list[str] = []

    def visit(template_key: str) -> None:
        if template_key in complete:
            return
        if template_key in visiting:
            start = visiting.index(template_key)
            cycle = " -> ".join((*visiting[start:], template_key))
            raise PlanningError(
                "planner.export.cycle",
                f"export template cycle detected: {cycle}",
            )

        template = pack.templates[template_key]
        if not isinstance(template, ExportTemplateDefinition):
            return
        visiting.append(template_key)
        for reference in template.exports:
            producer = reference.ref.key
            if isinstance(pack.templates[producer], ExportTemplateDefinition):
                visit(producer)
        visiting.pop()
        complete.add(template_key)
        ordered.append(template_key)

    for key, template in sorted(pack.templates.items()):
        if isinstance(template, ExportTemplateDefinition):
            visit(key)
    return tuple(ordered)


def _subjects(artifacts: tuple[PlannedFileArtifact, ...]) -> tuple[SubjectIdentity, ...]:
    identities = {subject for artifact in artifacts for subject in artifact.represented_subjects}
    return tuple(sorted(identities, key=lambda item: item.sort_key))


def _producer_stream(
    template: ExportTemplateDefinition,
    artifacts: tuple[PlannedFileArtifact, ...],
    *,
    axis: PartitionAxis | None = None,
    key: str | None = None,
) -> tuple[PlannedFileArtifact, ...]:
    stream: list[PlannedFileArtifact] = []
    seen: set[FileIdentity] = set()
    for reference in template.exports:
        producer_key = reference.ref.key
        producer_artifacts = [
            artifact for artifact in artifacts if artifact.template_key == producer_key
        ]
        if axis is not None and key is not None:
            producer_artifacts = [
                artifact
                for artifact in producer_artifacts
                if artifact.partition is not None
                and artifact.partition.axis == axis
                and artifact.partition.key == key
            ]
        producer_artifacts.sort(key=lambda item: (item.identity.stable_id, item.workspace_path))
        for artifact in producer_artifacts:
            if artifact.identity in seen:
                continue
            seen.add(artifact.identity)
            stream.append(artifact)
    return tuple(stream)


def _export_invocation(
    *,
    pack_activation: str,
    pack: DryvPack,
    template_key: str,
    template: ExportTemplateDefinition,
    partition: ExportPartition,
    boundary: str,
    indexes: SemanticIndexes,
    diagnostics: list[Diagnostic],
) -> TemplateInvocationPlan:
    output = resolve_output(
        template.output,
        partition=partition,
        indexes=indexes,
        template_key=template_key,
        diagnostics=diagnostics,
    )
    identity = InvocationIdentity(
        pack=pack_activation,
        template=template_key,
        kind="export",
        partition=partition.stable_id,
    )
    return TemplateInvocationPlan(
        identity=identity,
        pack=pack_activation,
        pack_key=pack.key,
        template_key=template_key,
        kind="export",
        partition=partition,
        represented_subjects=partition.represented_subjects,
        output=output,
        source_boundary=boundary,
        exports=tuple(item.ref.key for item in template.exports),
        barrel=template.barrel,
        provenance=InvocationProvenance(
            selection_key=None,
            scope=None,
            partition_axis=partition.axis.stable_id,
            partition_key=partition.key,
        ),
    )


def _attach_export_edges(
    barrel_files: tuple[PlannedFileArtifact, ...],
    producer_stream: tuple[PlannedFileArtifact, ...],
) -> tuple[tuple[PlannedFileArtifact, ...], tuple[ExportEdge, ...]]:
    edges: list[ExportEdge] = []
    updated: list[PlannedFileArtifact] = []
    for barrel in barrel_files:
        file_edges = tuple(
            ExportEdge(
                barrel=barrel.identity,
                producer=producer.identity,
                producer_template=producer.template_key,
                producer_path=producer.workspace_path,
                producer_symbols=producer.symbols,
                order=order,
            )
            for order, producer in enumerate(producer_stream)
        )
        edges.extend(file_edges)
        updated.append(barrel.with_exports(file_edges))
    return tuple(updated), tuple(edges)


def plan_export_templates(
    *,
    enabled: frozenset[str],
    pack_activation: str,
    pack: DryvPack,
    discovery: PackDiscoveryResult,
    indexes: SemanticIndexes,
    destinations: DestinationRoots,
    producer_invocations: tuple[TemplateInvocationPlan, ...],
    producer_artifacts: tuple[PlannedFileArtifact, ...],
    producer_ownership: tuple[InvocationOwnershipEdge, ...],
    diagnostics: list[Diagnostic],
) -> tuple[
    tuple[TemplateInvocationPlan, ...],
    tuple[PlannedFileArtifact, ...],
    tuple[InvocationOwnershipEdge, ...],
    tuple[ExportEdge, ...],
]:
    boundaries = template_source_boundaries(discovery)
    invocations = list(producer_invocations)
    artifacts = list(producer_artifacts)
    ownership = list(producer_ownership)
    export_edges: list[ExportEdge] = []
    axis_cache: dict[str, PartitionAxis] = {}

    for template_key in export_template_order(pack):
        template = pack.templates[template_key]
        if template.when is not None and template.when not in enabled:
            continue
        if not isinstance(template, ExportTemplateDefinition):
            raise AssertionError("export order returned a non-export template")

        planned: list[tuple[TemplateInvocationPlan, tuple[PlannedFileArtifact, ...]]] = []
        current_artifacts = tuple(artifacts)

        if template.barrel == "all":
            stream = _producer_stream(template, current_artifacts)
            partition = ExportPartition(
                template_key=template_key,
                axis=PartitionAxis(kind="all"),
                key=template_key,
                represented_subjects=_subjects(stream),
            )
            planned.append(
                (
                    _export_invocation(
                        pack_activation=pack_activation,
                        pack=pack,
                        template_key=template_key,
                        template=template,
                        partition=partition,
                        boundary=boundaries[template_key],
                        indexes=indexes,
                        diagnostics=diagnostics,
                    ),
                    stream,
                )
            )
        else:
            axis = template_partition_axis(
                pack,
                template_key,
                cache=axis_cache,
            )
            if axis.kind in {"all", "global"}:
                stream = _producer_stream(template, current_artifacts)
                if stream:
                    diagnostics.append(
                        warning(
                            "planner.export.redundant_each",
                            (
                                f"template {template_key!r} uses barrel: each over only "
                                "aggregate/global producer partitions"
                            ),
                            source="pack",
                        )
                    )
                    partition = ExportPartition(
                        template_key=template_key,
                        axis=PartitionAxis(kind="global"),
                        key="singleton",
                        represented_subjects=_subjects(stream),
                    )
                    planned.append(
                        (
                            _export_invocation(
                                pack_activation=pack_activation,
                                pack=pack,
                                template_key=template_key,
                                template=template,
                                partition=partition,
                                boundary=boundaries[template_key],
                                indexes=indexes,
                                diagnostics=diagnostics,
                            ),
                            stream,
                        )
                    )
            else:
                keys = sorted(
                    {
                        artifact.partition.key
                        for artifact in current_artifacts
                        if artifact.template_key in {item.ref.key for item in template.exports}
                        and artifact.partition is not None
                        and artifact.partition.axis == axis
                    }
                )
                for key in keys:
                    stream = _producer_stream(
                        template,
                        current_artifacts,
                        axis=axis,
                        key=key,
                    )
                    partition = ExportPartition(
                        template_key=template_key,
                        axis=axis,
                        key=key,
                        represented_subjects=_subjects(stream),
                    )
                    planned.append(
                        (
                            _export_invocation(
                                pack_activation=pack_activation,
                                pack=pack,
                                template_key=template_key,
                                template=template,
                                partition=partition,
                                boundary=boundaries[template_key],
                                indexes=indexes,
                                diagnostics=diagnostics,
                            ),
                            stream,
                        )
                    )

        for invocation, stream in planned:
            new_files, new_ownership = expand_planned_files(
                pack_activation=pack_activation,
                pack_key=pack.key,
                discovery=discovery,
                invocations=(invocation,),
                destinations=destinations,
                indexes=indexes,
                include_global_resources=False,
            )
            updated_files, edges = _attach_export_edges(new_files, stream)
            invocations.append(invocation)
            artifacts.extend(updated_files)
            ownership.extend(new_ownership)
            export_edges.extend(edges)

    return (
        tuple(
            sorted(
                invocations,
                key=lambda item: (
                    item.template_key,
                    item.identity.partition,
                    item.identity.stable_id,
                ),
            )
        ),
        tuple(sorted(artifacts, key=lambda item: item.sort_key)),
        tuple(
            sorted(
                ownership,
                key=lambda item: (
                    item.invocation.stable_id,
                    item.artifact.stable_id,
                ),
            )
        ),
        tuple(
            sorted(
                export_edges,
                key=lambda item: (
                    item.barrel.stable_id,
                    item.sort_key,
                ),
            )
        ),
    )
