from __future__ import annotations

from pathlib import PurePosixPath

from dryv.engine.contracts.engine import Diagnostic
from dryv.engine.contracts.generation.packs import (
    DryvPack,
    GlobalTemplateDefinition,
    NeedReference,
    OutputDefinition,
    SelectionTemplateDefinition,
    TemplateReference,
)
from dryv.engine.contracts.generation.usage.packs import OutputOverrideDefinition
from dryv.engine.modules.generation.packs import PackDiscoveryResult
from dryv.engine.modules.generation.planning.models import (
    InvocationIdentity,
    InvocationProvenance,
    PlanningError,
    TemplateInvocationPlan,
)
from dryv.engine.modules.generation.planning.resolution.expressions import resolve_output
from dryv.engine.modules.generation.planning.selection import (
    SemanticIndexes,
    plan_selection_partitions,
)


def template_source_boundaries(discovery: PackDiscoveryResult) -> dict[str, str]:
    boundaries: dict[str, str] = {}
    for resource in discovery.files:
        if resource.template_key is None:
            continue
        parts = PurePosixPath(resource.source_relative_path).parts
        marker = f"{{{resource.template_key}}}"
        marker_index = parts.index(marker)
        boundary = str(PurePosixPath(*parts[: marker_index + 1]))
        previous = boundaries.get(resource.template_key)
        if previous is not None and previous != boundary:
            raise PlanningError(
                "planner.template.boundary_ambiguous",
                (
                    f"template {resource.template_key!r} has more than one source boundary: "
                    f"{previous!r} and {boundary!r}"
                ),
                source="pack",
            )
        boundaries[resource.template_key] = boundary
    return boundaries


def plan_producer_invocations(
    *,
    enabled: frozenset[str],
    pack_activation: str,
    pack: DryvPack,
    discovery: PackDiscoveryResult,
    indexes: SemanticIndexes,
    diagnostics: list[Diagnostic],
    output_overrides: dict[str, OutputOverrideDefinition] | None = None,
) -> tuple[TemplateInvocationPlan, ...]:
    boundaries = template_source_boundaries(discovery)
    invocations: list[TemplateInvocationPlan] = []
    overrides = output_overrides or {}

    for template_key, template in sorted(pack.templates.items()):
        if template.when is not None and template.when not in enabled:
            continue
        template_output = _merged_output(template.output, overrides.get(template_key))
        if isinstance(template, SelectionTemplateDefinition):
            selection_key = template.selection.key
            selection = pack.selections[selection_key]
            partitions = plan_selection_partitions(selection_key, selection, indexes, diagnostics)
            for partition in partitions:
                output = resolve_output(
                    template_output,
                    partition=partition,
                    indexes=indexes,
                    template_key=template_key,
                    diagnostics=diagnostics,
                )
                identity = InvocationIdentity(
                    pack=pack_activation,
                    template=template_key,
                    kind="selection",
                    partition=partition.stable_id,
                )
                invocations.append(
                    TemplateInvocationPlan(
                        identity=identity,
                        pack=pack_activation,
                        pack_key=pack.key,
                        template_key=template_key,
                        kind="selection",
                        partition=partition,
                        represented_subjects=partition.represented_subjects,
                        output=output,
                        source_boundary=boundaries[template_key],
                        imports=tuple(
                            item.ref.key
                            for item in template.imports or []
                            if isinstance(item, TemplateReference)
                        ),
                        member_imports=tuple(
                            item.ref.key
                            for item in template.imports or []
                            if isinstance(item, TemplateReference) and item.members
                        ),
                        transitive_imports=frozenset(
                            (
                                item.ref.key
                                if isinstance(item, TemplateReference)
                                else f"need:{item.ref.slot}"
                            )
                            for item in template.imports or []
                            if item.transitive
                        ),
                        need_imports=tuple(
                            item.ref.slot
                            for item in template.imports or []
                            if isinstance(item, NeedReference)
                        ),
                        provenance=InvocationProvenance(
                            selection_key=selection_key,
                            scope=selection.scope,
                            partition_axis=partition.axis.stable_id,
                            partition_key=partition.key,
                        ),
                    )
                )
        elif isinstance(template, GlobalTemplateDefinition):
            output = resolve_output(
                template_output,
                partition=None,
                indexes=indexes,
                template_key=template_key,
                diagnostics=diagnostics,
            )
            identity = InvocationIdentity(
                pack=pack_activation,
                template=template_key,
                kind="global",
                partition="global",
            )
            invocations.append(
                TemplateInvocationPlan(
                    identity=identity,
                    pack=pack_activation,
                    pack_key=pack.key,
                    template_key=template_key,
                    kind="global",
                    partition=None,
                    represented_subjects=(),
                    output=output,
                    source_boundary=boundaries[template_key],
                )
            )

    return tuple(
        sorted(
            invocations,
            key=lambda item: (
                item.template_key,
                item.identity.partition,
                item.identity.stable_id,
            ),
        )
    )


def _merged_output(
    base: OutputDefinition | None,
    override: OutputOverrideDefinition | None,
) -> OutputDefinition | None:
    if override is None:
        return base
    return override.apply_to(base)
