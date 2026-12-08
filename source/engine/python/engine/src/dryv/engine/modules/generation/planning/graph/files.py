from __future__ import annotations

from collections import defaultdict
from pathlib import PurePosixPath

from dryv.engine.modules.generation.packs import DiscoveredPackFile, PackDiscoveryResult
from dryv.engine.modules.generation.planning.models import (
    DestinationRoots,
    FileIdentity,
    FileProvenance,
    InvocationOwnershipEdge,
    PlannedFileArtifact,
    PlanningError,
    TemplateInvocationPlan,
)
from dryv.engine.modules.generation.planning.resolution.expressions import resolve_filename
from dryv.engine.modules.generation.planning.selection import SemanticIndexes


def _joined(parts: tuple[str, ...]) -> str:
    if not parts:
        raise PlanningError(
            "planner.path.empty",
            "planned file path must contain at least one path segment",
        )
    path = PurePosixPath(*parts)
    value = str(path)
    if not value or value == "." or path.is_absolute() or ".." in path.parts or "\\" in value:
        raise PlanningError(
            "planner.path.invalid",
            f"planned output path {value!r} is not a safe portable relative path",
        )
    return value


def _destination_path(destination_root: str, pack_path: str) -> str:
    if destination_root in {"", "."}:
        return pack_path
    root = PurePosixPath(destination_root)
    if root.is_absolute() or ".." in root.parts or "\\" in destination_root:
        raise PlanningError(
            "planner.path.destination_invalid",
            f"usage destination {destination_root!r} is not a portable project-relative path",
            source="usage",
        )
    return _joined((*root.parts, *PurePosixPath(pack_path).parts))


def _template_layout(
    resource: DiscoveredPackFile,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    if resource.template_key is None:
        raise ValueError("template layout requires a template-owned resource")
    source_parts = PurePosixPath(resource.source_relative_path).parts
    marker = f"{{{resource.template_key}}}"
    marker_index = source_parts.index(marker)
    output_parts = PurePosixPath(resource.static_output_path).parts
    return output_parts[:marker_index], output_parts[marker_index:]


def _global_file(
    *,
    pack_activation: str,
    pack_key: str,
    resource: DiscoveredPackFile,
    destinations: DestinationRoots,
    indexes: SemanticIndexes,
) -> PlannedFileArtifact:
    parts = PurePosixPath(resource.static_output_path).parts
    if not parts:
        raise PlanningError(
            "planner.path.empty",
            f"global resource {resource.source_relative_path!r} has no output path",
        )
    resolved_filename = resolve_filename(
        parts[-1],
        partition=None,
        indexes=indexes,
        output_name=None,
        field=f"global resource {resource.source_relative_path}",
    )
    pack_path = _joined((*parts[:-1], resolved_filename))
    destination_name, destination_root = destinations.resolve(None)
    workspace_path = _destination_path(destination_root, pack_path)
    identity = FileIdentity(
        pack=pack_activation,
        owner=f"global:{resource.source_relative_path}",
        invocation="global",
        source=resource.source_relative_path,
    )
    return PlannedFileArtifact(
        identity=identity,
        pack=pack_activation,
        pack_key=pack_key,
        template_key=None,
        invocation=None,
        partition=None,
        source_resource=resource,
        ownership=resource.ownership,
        destination_name=destination_name,
        source_path=resource.source_path,
        pack_path=pack_path,
        workspace_path=workspace_path,
        mode=resource.mode,
        renderer=resource.renderer,
        represented_subjects=(),
        symbols=(),
        generated_dependencies=(),
        exports=(),
        provenance=FileProvenance(
            source_path=resource.source_path,
            static_prefix=tuple(parts[:-1]),
            output_path=(),
            static_suffix=(resolved_filename,),
            output_name=None,
            renderer_extension=resource.renderer_extension,
        ),
    )


def _template_file(
    *,
    resource: DiscoveredPackFile,
    invocation: TemplateInvocationPlan,
    destinations: DestinationRoots,
    indexes: SemanticIndexes,
    attach_symbols: bool,
) -> tuple[PlannedFileArtifact, InvocationOwnershipEdge]:
    prefix, suffix = _template_layout(resource)
    if not suffix:
        raise PlanningError(
            "planner.path.empty",
            f"template resource {resource.source_relative_path!r} has no emitted filename",
        )
    filename = resolve_filename(
        suffix[-1],
        partition=invocation.partition,
        indexes=indexes,
        output_name=invocation.output.name,
        field=f"template {invocation.template_key!r} filename {resource.source_relative_path!r}",
    )
    resolved_suffix = (*suffix[:-1], filename)
    pack_path = _joined((*prefix, *invocation.output.path, *resolved_suffix))
    destination_name, destination_root = destinations.resolve(invocation.output.destination)
    workspace_path = _destination_path(destination_root, pack_path)
    identity = FileIdentity(
        pack=invocation.pack,
        owner=invocation.template_key,
        invocation=invocation.identity.stable_id,
        source=resource.source_relative_path,
    )
    artifact = PlannedFileArtifact(
        identity=identity,
        pack=invocation.pack,
        pack_key=invocation.pack_key,
        template_key=invocation.template_key,
        invocation=invocation.identity,
        partition=invocation.partition,
        source_resource=resource,
        ownership=resource.ownership,
        destination_name=destination_name,
        source_path=resource.source_path,
        pack_path=pack_path,
        workspace_path=workspace_path,
        mode=resource.mode,
        renderer=resource.renderer,
        represented_subjects=invocation.represented_subjects,
        symbols=invocation.output.symbols if attach_symbols else (),
        generated_dependencies=(),
        exports=(),
        provenance=FileProvenance(
            source_path=resource.source_path,
            static_prefix=prefix,
            output_path=invocation.output.path,
            static_suffix=resolved_suffix,
            output_name=invocation.output.name,
            renderer_extension=resource.renderer_extension,
        ),
        selection_key=(
            invocation.provenance.selection_key if invocation.provenance is not None else None
        ),
    )
    return artifact, InvocationOwnershipEdge(invocation=invocation.identity, artifact=identity)


def expand_planned_files(
    *,
    pack_activation: str,
    pack_key: str,
    discovery: PackDiscoveryResult,
    invocations: tuple[TemplateInvocationPlan, ...],
    destinations: DestinationRoots,
    indexes: SemanticIndexes,
    include_global_resources: bool,
) -> tuple[tuple[PlannedFileArtifact, ...], tuple[InvocationOwnershipEdge, ...]]:
    resources_by_template: dict[str, list[DiscoveredPackFile]] = defaultdict(list)
    global_resources: list[DiscoveredPackFile] = []
    for resource in discovery.files:
        if resource.template_key is None:
            global_resources.append(resource)
        else:
            resources_by_template[resource.template_key].append(resource)

    for resource_group in resources_by_template.values():
        resource_group.sort(key=lambda item: item.source_relative_path)
    global_resources.sort(key=lambda item: item.source_relative_path)

    invocation_by_template: dict[str, list[TemplateInvocationPlan]] = defaultdict(list)
    for invocation in invocations:
        invocation_by_template[invocation.template_key].append(invocation)
    for invocation_group in invocation_by_template.values():
        invocation_group.sort(key=lambda item: item.identity.stable_id)

    artifacts: list[PlannedFileArtifact] = []
    ownership: list[InvocationOwnershipEdge] = []

    if include_global_resources:
        for resource in global_resources:
            artifacts.append(
                _global_file(
                    pack_activation=pack_activation,
                    pack_key=pack_key,
                    resource=resource,
                    destinations=destinations,
                    indexes=indexes,
                )
            )

    for template_key, template_invocations in sorted(invocation_by_template.items()):
        resources = resources_by_template.get(template_key, [])
        if not resources:
            raise PlanningError(
                "planner.template.resources_missing",
                f"template {template_key!r} has no discovered source resources",
                source="pack",
            )

        for invocation in template_invocations:
            if invocation.output.symbols and len(resources) != 1:
                raise PlanningError(
                    "planner.symbol.carrier_ambiguous",
                    (
                        f"template {template_key!r} invocation {invocation.identity.partition!r} "
                        f"declares symbols but expands to {len(resources)} files"
                    ),
                )
            attach_symbols = bool(invocation.output.symbols)
            for resource in resources:
                artifact, edge = _template_file(
                    resource=resource,
                    invocation=invocation,
                    destinations=destinations,
                    indexes=indexes,
                    attach_symbols=attach_symbols,
                )
                artifacts.append(artifact)
                ownership.append(edge)

    return (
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
    )
