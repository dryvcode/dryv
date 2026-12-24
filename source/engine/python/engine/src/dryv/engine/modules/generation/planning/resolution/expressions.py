from __future__ import annotations

import re
from dataclasses import dataclass, replace

from dryv.engine.contracts.engine import Diagnostic
from dryv.engine.contracts.generation.packs import OutputDefinition
from dryv.engine.modules.generation.planning.models import (
    InvocationPartition,
    PlannedSymbol,
    PlanningError,
    ResolvedTemplateOutput,
    SubjectIdentity,
    warning,
)
from dryv.engine.modules.generation.planning.selection.index import SemanticIndexes, reference_name

from .naming import NameVariants, name_variants

_TOKEN_PATTERN = re.compile(r"\$\(([^()]+)\)")


@dataclass(frozen=True, slots=True)
class PlanningEnvironment:
    subject: NameVariants | None = None
    feature: NameVariants | None = None
    scope: NameVariants | None = None
    group: NameVariants | None = None
    clashing: frozenset[str] = frozenset()


_clashing_cache: tuple[SemanticIndexes, frozenset[str]] | None = None


def _clashing_names(indexes: SemanticIndexes) -> frozenset[str]:
    """Local names that two or more groups both own, so a symbol must carry its group to stay unique.

    A pure function of the (immutable) indexes, and one planning run asks for it once per invocation,
    so the latest result is kept and reused while the same indexes are in use.
    """
    global _clashing_cache
    cached = _clashing_cache
    if cached is not None and cached[0] is indexes:
        return cached[1]
    result = _compute_clashing_names(indexes)
    _clashing_cache = (indexes, result)
    return result


def _compute_clashing_names(indexes: SemanticIndexes) -> frozenset[str]:
    owners: dict[tuple[str, str], set[str]] = {}
    for identity, group_ref in indexes.ownership.group_by_subject.items():
        key = (identity.subject, name_variants(identity.local_name).local)
        owners.setdefault(key, set()).add(group_ref)
    return frozenset(local for (_, local), groups in owners.items() if len(groups) > 1)


def _member_names(subject: SubjectIdentity, indexes: SemanticIndexes) -> NameVariants:
    owner = (
        indexes.ownership.group_for(subject) if subject.subject.startswith("property.") else None
    )
    return name_variants(subject.local_name, owner)


def _subject_names(partition: InvocationPartition, indexes: SemanticIndexes) -> NameVariants | None:
    if partition.axis.kind != "subject":
        return None
    unique = tuple(
        sorted(
            {item for item in partition.represented_subjects},
            key=lambda item: item.sort_key,
        )
    )
    if len(unique) != 1:
        raise PlanningError(
            "planner.expression.subject_ambiguous",
            (
                f"partition {partition.stable_id!r} has a subject axis but represents "
                f"{len(unique)} canonical subjects"
            ),
        )
    return _member_names(unique[0], indexes)


def planning_environment(
    partition: InvocationPartition | None,
    indexes: SemanticIndexes,
) -> PlanningEnvironment:
    if partition is None:
        return PlanningEnvironment()

    subject = _subject_names(partition, indexes)
    feature_ref: str | None = None
    group_ref: str | None = None

    if partition.axis.kind == "feature":
        feature_ref = partition.key
        group_ref = indexes.ownership.group_for_feature(feature_ref)
    elif partition.axis.kind == "scope":
        group_ref = "#/groups/" + partition.key.rsplit(".", 1)[0]
    elif partition.axis.kind == "group":
        group_ref = partition.key
    elif partition.axis.kind == "subject":
        identity = partition.represented_subjects[0]
        feature_ref = indexes.ownership.feature_for(identity)
        group_ref = indexes.ownership.group_for(identity)

    scope = (
        partition.key
        if partition.axis.kind == "scope"
        else indexes.ownership.scope_by_feature.get(feature_ref or "")
    )
    return PlanningEnvironment(
        scope=name_variants(scope) if scope else None,
        clashing=_clashing_names(indexes),
        subject=subject,
        feature=name_variants(reference_name(feature_ref)) if feature_ref is not None else None,
        group=name_variants(reference_name(group_ref)) if group_ref is not None else None,
    )


def _variant(
    names: NameVariants,
    variant: str,
    *,
    group: NameVariants | None = None,
    clashing: frozenset[str] = frozenset(),
) -> str | None:
    if variant == "scoped":
        if names.local in clashing and group is not None:
            return f"{group.pascal}{names.pascal}"
        return names.pascal
    if variant == "raw":
        return names.raw
    if variant == "local":
        return names.local
    if variant == "qualified":
        return names.qualified
    if variant == "camel":
        return names.camel
    if variant == "pascal":
        return names.pascal
    if variant == "snake":
        return names.snake
    if variant == "kebab":
        return names.kebab
    if variant == "constant":
        return names.constant
    if variant == "title":
        return names.title
    raise AssertionError(f"unhandled planning name variant {variant!r}")


def _root(environment: PlanningEnvironment, root: str) -> NameVariants | None:
    if root == "subject":
        return environment.subject
    if root == "feature":
        return environment.feature
    if root == "scope":
        return environment.scope
    if root == "group":
        return environment.group
    raise PlanningError(
        "planner.expression.root_unknown",
        f"planning expression uses unknown root {root!r}",
    )


def resolve_planning_text(
    value: str,
    *,
    environment: PlanningEnvironment,
    field: str,
    path_segment: bool = False,
) -> str:
    def replace(match: re.Match[str]) -> str:
        expression = match.group(1)
        parts = expression.split(".")
        if len(parts) != 3 or parts[1] != "name":
            raise PlanningError(
                "planner.expression.invalid",
                f"{field} contains invalid planning expression {match.group(0)!r}",
            )
        root_name = parts[0]
        variant = parts[2]
        names = _root(environment, root_name)
        if names is None:
            raise PlanningError(
                "planner.expression.root_unavailable",
                (
                    f"{field} uses {root_name!r}, but that scalar planning root is not "
                    "structurally available for this partition"
                ),
            )
        resolved = _variant(names, variant, group=environment.group, clashing=environment.clashing)
        if resolved is None:
            raise PlanningError(
                "planner.expression.name_variant_unavailable",
                (
                    f"{field} requests name variant {variant!r}, but it is not available "
                    f"for planning root {root_name!r}"
                ),
            )
        return resolved

    resolved = _TOKEN_PATTERN.sub(replace, value)
    if "$" in resolved or "(" in resolved or ")" in resolved:
        raise PlanningError(
            "planner.expression.invalid",
            f"{field} contains malformed planning interpolation",
        )
    if not resolved:
        raise PlanningError(
            "planner.expression.empty",
            f"{field} resolved to an empty value",
        )
    if path_segment and (resolved in {".", ".."} or "/" in resolved or "\\" in resolved):
        raise PlanningError(
            "planner.path.invalid",
            f"{field} must resolve to one portable path segment",
        )
    return resolved


def resolve_output(
    output: OutputDefinition | None,
    *,
    partition: InvocationPartition | None,
    indexes: SemanticIndexes,
    template_key: str,
    diagnostics: list[Diagnostic],
) -> ResolvedTemplateOutput:
    if output is None:
        return ResolvedTemplateOutput()

    environment = planning_environment(partition, indexes)
    resolved_name: str | None = None
    if output.name is not None:
        if "$(" not in output.name:
            diagnostics.append(
                warning(
                    "planner.output.static_name",
                    (
                        f"template {template_key!r} declares static output.name; static "
                        "filename structure should normally live in the pack filesystem"
                    ),
                    source="pack",
                )
            )
        resolved_name = resolve_planning_text(
            output.name,
            environment=environment,
            field=f"templates.{template_key}.output.name",
            path_segment=True,
        )

    resolved_path: list[str] = []
    for index, segment in enumerate(output.path or []):
        if (
            environment.scope is None
            and environment.group is not None
            and re.fullmatch(r"\$\(scope\.name\.[a-z]+\)", segment)
        ):
            continue
        if "$(" not in segment:
            diagnostics.append(
                warning(
                    "planner.output.static_path_segment",
                    (
                        f"template {template_key!r} output.path segment {segment!r} is static; "
                        "static directory structure should normally live in the pack filesystem"
                    ),
                    source="pack",
                )
            )
        resolved_path.append(
            resolve_planning_text(
                segment,
                environment=environment,
                field=f"templates.{template_key}.output.path[{index}]",
                path_segment=True,
            )
        )

    symbols: list[PlannedSymbol] = []
    members: list[tuple[SubjectIdentity, PlannedSymbol]] = []
    if (
        output.symbol is not None
        and partition is not None
        and partition.axis.kind in {"feature", "group", "scope"}
        and "$(subject." in output.symbol
    ):
        seen: set[str] = set()
        for subject in partition.represented_subjects:
            value = resolve_planning_text(
                output.symbol,
                environment=replace(environment, subject=_member_names(subject, indexes)),
                field=f"templates.{template_key}.output.symbol",
            )
            if value in seen:
                raise PlanningError(
                    "planner.symbol.duplicate_member",
                    f"template {template_key!r} declares {value!r} twice in {partition.key!r}",
                )
            seen.add(value)
            members.append((subject, PlannedSymbol(key=None, value=value)))
    elif output.symbol is not None:
        symbols.append(
            PlannedSymbol(
                key=None,
                value=resolve_planning_text(
                    output.symbol,
                    environment=environment,
                    field=f"templates.{template_key}.output.symbol",
                ),
            )
        )
    for key, value in sorted((output.symbols or {}).items()):
        symbols.append(
            PlannedSymbol(
                key=key,
                value=resolve_planning_text(
                    value,
                    environment=environment,
                    field=f"templates.{template_key}.output.symbols.{key}",
                ),
            )
        )

    return ResolvedTemplateOutput(
        name=resolved_name,
        path=tuple(resolved_path),
        symbols=tuple(symbols),
        members=tuple(members),
        destination=output.destination,
    )


def resolve_filename(
    value: str,
    *,
    partition: InvocationPartition | None,
    indexes: SemanticIndexes,
    output_name: str | None,
    field: str,
) -> str:
    environment = planning_environment(partition, indexes)
    if "$(name)" in value:
        if output_name is None:
            raise PlanningError(
                "planner.expression.name_unavailable",
                f"{field} uses $(name) but the owning template has no resolved output.name",
            )
        value = value.replace("$(name)", output_name)
    return resolve_planning_text(
        value,
        environment=environment,
        field=field,
        path_segment=True,
    )
