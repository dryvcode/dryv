"""Resolve one generated unit's declarative actions to exact argv."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from dryv.engine.contracts.engine import ActionInvocation as PublicActionInvocation
from dryv.engine.contracts.engine import EngineProject
from dryv.engine.contracts.engine import ResolvedAction as PublicResolvedAction
from dryv.engine.contracts.generation.actions import (
    ANY_VERSION,
    ActionCommand,
    ActionDefinition,
    ActionOverrides,
    ActionSet,
    ChoiceGroup,
    DependencySpecArg,
    RunnerDependencySpecArg,
    ScopedDependencyArg,
)
from dryv.engine.contracts.generation.packs import DryvPack, PackDependencies
from dryv.engine.contracts.generation.usage import DryvUsage
from dryv.engine.modules.generation.planning import GenerationPlan
from dryv.engine.modules.semantic.loading import load_project_entrypoint, load_workspace_document

from .action_dependency_versions import merge_dependency_version as merge_dependency_version
from .action_expansion import ActionExpansionError, expand_argv

ActionStage = Literal["files", "final"]
ACTION_STAGES: tuple[ActionStage, ...] = ("files", "final")
DEPENDENCY_SCOPES: tuple[Literal["runtime", "dev"], ...] = ("runtime", "dev")


@dataclass(frozen=True, slots=True)
class ActionContribution:
    pack: str
    actions: ActionSet
    choose: dict[str, ChoiceGroup]
    dependencies: dict[str, dict[str, str]]
    files: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ActionInvocation:
    argv: tuple[str, ...]
    scope: Literal["runtime", "dev"] | None = None
    optional: bool = False


@dataclass(frozen=True, slots=True)
class ResolvedAction:
    stage: ActionStage
    id: str
    origins: tuple[str, ...]
    candidate: str | None
    files: tuple[str, ...]
    invocations: tuple[ActionInvocation, ...]


class ActionResolutionError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _expanded_candidates(commands: list[ActionCommand | str]) -> dict[str, ActionInvocation]:
    candidates: dict[str, ActionInvocation] = {}
    for command in commands:
        if isinstance(command, str):
            raise ActionResolutionError(
                "actions.command.unresolved", f"unresolved project command {command!r}"
            )
        try:
            expanded = expand_argv(command.run)
        except ActionExpansionError as exc:
            raise ActionResolutionError("actions.argv.invalid", str(exc)) from exc
        if command.id is not None and len(expanded) != 1:
            raise ActionResolutionError(
                "actions.candidate.grouped_id", "grouped commands cannot use one explicit ID"
            )
        for argv in expanded:
            key = command.id or argv[0]
            if key in candidates:
                raise ActionResolutionError(
                    "actions.candidate.duplicate", f"candidate {key!r} is declared twice"
                )
            candidates[key] = ActionInvocation(argv=argv, optional=command.optional)
    return candidates


def _selected_candidate(
    candidates: dict[str, ActionInvocation],
    groups: dict[str, ChoiceGroup],
    choices: dict[str, str],
) -> tuple[str | None, ActionInvocation | None]:
    if not candidates:
        return None, None
    if len(candidates) == 1:
        key = next(iter(candidates))
        return key, candidates[key]
    matching = [
        (name, group)
        for name, group in groups.items()
        if any(option in candidates for option in group.options)
    ]
    if len(matching) != 1:
        raise ActionResolutionError(
            "actions.choice.ambiguous", "multiple command candidates require one choice group"
        )
    name, group = matching[0]
    choice = choices.get(name, group.options[0])
    if choice not in group.options or choice not in candidates:
        raise ActionResolutionError(
            "actions.choice.unsupported", f"choice {choice!r} is unavailable for {name!r}"
        )
    return choice, candidates[choice]


def _dependency_tokens(
    definition: ActionDefinition,
    scope: str,
    candidate: str,
    dependencies: dict[str, str],
) -> tuple[str, ...]:
    assert definition.dependencies is not None
    result: list[str] = []
    for item in definition.dependencies.args:
        if isinstance(item, RunnerDependencySpecArg):
            spec_matches = [
                value
                for key, value in item.root.items()
                if candidate
                in (key[1:-1].split("|") if key.startswith("(") and key.endswith(")") else [key])
            ]
            if len(spec_matches) > 1:
                raise ActionResolutionError(
                    "actions.dependencies.ambiguous",
                    f"dependency format args overlap for {candidate!r}",
                )
            if not spec_matches:
                raise ActionResolutionError(
                    "actions.dependencies.format_missing",
                    f"dependency format args are missing for {candidate!r}",
                )
            spec = spec_matches[0]
            for name, version in sorted(dependencies.items()):
                pattern = spec.any if version == ANY_VERSION else spec.pinned
                result.append(pattern.replace("$(name)", name).replace("$(version)", version))
            continue
        if isinstance(item, (str, DependencySpecArg)):
            for name, version in sorted(dependencies.items()):
                if isinstance(item, DependencySpecArg):
                    pattern = item.any if version == ANY_VERSION else item.pinned
                elif version == ANY_VERSION and "$(version)" in item:
                    raise ActionResolutionError(
                        "actions.dependencies.any_unsupported",
                        f"{name!r} accepts any version, but the install args only write a "
                        "pinned form; use { pinned: ..., any: ... }",
                    )
                else:
                    pattern = item
                result.append(pattern.replace("$(name)", name).replace("$(version)", version))
            continue
        assert isinstance(item, ScopedDependencyArg)
        choices = item.runtime if scope == "runtime" else item.dev
        if choices is None:
            continue
        matches = [
            value
            for key, value in choices.items()
            if candidate
            in (key[1:-1].split("|") if key.startswith("(") and key.endswith(")") else [key])
        ]
        if len(matches) > 1:
            raise ActionResolutionError(
                "actions.dependencies.ambiguous", f"dependency args overlap for {candidate!r}"
            )
        if matches:
            result.extend(matches[0])
    return tuple(result)


def _order(
    stage: ActionStage,
    actions: dict[str, list[tuple[ActionContribution, ActionDefinition]]],
    overrides: ActionOverrides,
) -> list[str]:
    edges: dict[str, set[str]] = {key: set() for key in actions}
    for action_id, entries in actions.items():
        for _, definition in entries:
            policy = overrides.files if stage == "files" else overrides.final
            override = policy.get(action_id)
            after = (
                override.after
                if override is not None and override.after is not None
                else definition.after
            )
            for predecessor in after:
                if predecessor not in actions:
                    raise ActionResolutionError(
                        "actions.after.missing",
                        f"{stage}.{action_id} refers to missing action {predecessor!r}",
                    )
                edges[action_id].add(predecessor)
    contributors = {entry[0].pack: entry[0] for entries in actions.values() for entry in entries}
    for contribution in contributors.values():
        stage_actions = (
            contribution.actions.files if stage == "files" else contribution.actions.final
        )
        previous: str | None = None
        for action_id in stage_actions:
            if action_id not in actions:
                continue
            if previous is not None and action_id not in edges[previous]:
                edges[action_id].add(previous)
            previous = action_id
    ordered: list[str] = []
    remaining = set(actions)
    while remaining:
        ready = sorted(key for key in remaining if not edges[key] & remaining)
        if not ready:
            constraints = ", ".join(
                f"{key} after {','.join(sorted(edges[key] & remaining))}"
                for key in sorted(remaining)
            )
            raise ActionResolutionError(
                "actions.after.cycle", f"{stage} actions contain a cycle: {constraints}"
            )
        current = ready[0]
        ordered.append(current)
        remaining.remove(current)
    return ordered


def resolve_unit_actions(
    contributions: tuple[ActionContribution, ...],
    *,
    choices: dict[str, str] | None = None,
    overrides: ActionOverrides | None = None,
) -> tuple[ResolvedAction, ...]:
    """Resolve actions for one destination without inspecting the host environment."""
    destination_choices = choices or {}
    policy = overrides or ActionOverrides()
    groups: dict[str, ChoiceGroup] = {}
    merged_dependencies: dict[str, dict[str, str]] = {"runtime": {}, "dev": {}}
    actions: dict[ActionStage, dict[str, list[tuple[ActionContribution, ActionDefinition]]]] = {
        "files": defaultdict(list),
        "final": defaultdict(list),
    }
    for contribution in contributions:
        for name, group in contribution.choose.items():
            previous = groups.setdefault(name, group)
            if previous != group:
                raise ActionResolutionError(
                    "actions.choice.conflict", f"choice group {name!r} conflicts"
                )
        for scope, requirements in contribution.dependencies.items():
            if scope not in merged_dependencies:
                raise ActionResolutionError(
                    "actions.dependencies.scope", f"invalid scope {scope!r}"
                )
            for name, version in requirements.items():
                merged = merge_dependency_version(merged_dependencies[scope].get(name), version)
                if merged is None:
                    raise ActionResolutionError(
                        "actions.dependencies.conflict",
                        f"dependency {name!r} has conflicting versions",
                    )
                merged_dependencies[scope][name] = merged
        for stage in ACTION_STAGES:
            declared = (
                contribution.actions.files if stage == "files" else contribution.actions.final
            )
            for action_id, definition in declared.items():
                actions[stage][action_id].append((contribution, definition))
    all_files = tuple(
        sorted({file for contribution in contributions for file in contribution.files})
    )
    own_actions: dict[ActionStage, dict[str, ActionDefinition]] = {"files": {}, "final": {}}
    for stage in ACTION_STAGES:
        stage_policy = policy.files if stage == "files" else policy.final
        for action_id, configured in stage_policy.items():
            if action_id in actions[stage]:
                continue
            if configured.disable:
                raise ActionResolutionError(
                    "actions.override.unknown", f"cannot disable undeclared {stage}.{action_id}"
                )
            if not configured.commands:
                raise ActionResolutionError(
                    "actions.override.commands", f"new {stage}.{action_id} needs commands"
                )
            definition = ActionDefinition.model_validate(
                {
                    **configured.model_dump(exclude_unset=True, exclude={"disable"}),
                    "stage": stage,
                }
            )
            own_actions[stage][action_id] = definition
    if own_actions["files"] or own_actions["final"]:
        own_contribution = ActionContribution(
            pack="usage",
            actions=ActionSet(files=own_actions["files"], final=own_actions["final"]),
            choose={},
            dependencies={"runtime": {}, "dev": {}},
            files=all_files,
        )
        for stage in ACTION_STAGES:
            for action_id, definition in own_actions[stage].items():
                actions[stage][action_id].append((own_contribution, definition))
    unknown_choices = set(destination_choices) - set(groups)
    if unknown_choices:
        raise ActionResolutionError(
            "actions.choice.unknown", f"undeclared choice {min(unknown_choices)!r}"
        )
    result: list[ResolvedAction] = []
    for stage in ACTION_STAGES:
        stage_policy = policy.files if stage == "files" else policy.final
        for action_id in _order(stage, actions[stage], policy):
            entries = actions[stage][action_id]
            override = stage_policy.get(action_id)
            if override is not None and override.disable:
                continue
            usage_definition = next(
                (
                    definition
                    for contribution, definition in entries
                    if contribution.pack == "usage"
                ),
                None,
            )
            base = usage_definition or entries[0][1]
            if (
                any(
                    entry[1].commands != base.commands or entry[1].dependencies != base.dependencies
                    for entry in entries[1:]
                )
                and usage_definition is None
            ):
                origins = ", ".join(sorted({entry[0].pack for entry in entries}))
                raise ActionResolutionError(
                    "actions.batch.conflict",
                    f"{stage}.{action_id} has incompatible contributions from {origins}: their commands "
                    f"or dependency arguments differ. Declare {stage}.{action_id} under `actions` in "
                    "dryv.yaml to choose one definition.",
                )
            effective = base.model_copy(
                update={
                    key: getattr(override, key) for key in override.model_fields_set - {"disable"}
                }
                if override
                else {}
            )
            candidates = _expanded_candidates(effective.commands)
            candidate, command = _selected_candidate(candidates, groups, destination_choices)
            files = (
                tuple(
                    sorted(
                        {
                            path
                            for contribution, definition in entries
                            for path in contribution.files
                            if (
                                effective.extensions
                                if override is not None
                                and "extensions" in override.model_fields_set
                                else definition.extensions
                            )
                            is None
                            or any(
                                path.endswith(ext)
                                for ext in (
                                    effective.extensions
                                    if override is not None
                                    and "extensions" in override.model_fields_set
                                    else definition.extensions
                                )
                                or ()
                            )
                        }
                    )
                )
                if stage == "files"
                else ()
            )
            invocations: list[ActionInvocation] = []
            if candidate is not None and command is not None:
                argv = command.argv
                if effective.dependencies is not None:
                    for scope in DEPENDENCY_SCOPES:
                        requirements = merged_dependencies[scope]
                        if requirements:
                            invocations.append(
                                ActionInvocation(
                                    argv=argv
                                    + _dependency_tokens(effective, scope, candidate, requirements),
                                    scope=scope,
                                    optional=command.optional,
                                )
                            )
                elif stage == "files":
                    if files:
                        expanded = tuple(
                            word
                            for token in argv
                            for word in (files if token == "$(files)" else (token,))
                        )
                        invocations.append(
                            ActionInvocation(argv=expanded, optional=command.optional)
                        )
                else:
                    invocations.append(command)
            result.append(
                ResolvedAction(
                    stage=stage,
                    id=action_id,
                    origins=tuple(sorted(contribution.pack for contribution, _ in entries)),
                    candidate=candidate,
                    files=files,
                    invocations=tuple(invocations),
                )
            )
    return tuple(result)


def resolve_project_actions(
    project: EngineProject, plan: GenerationPlan
) -> list[PublicResolvedAction]:
    usage = load_project_entrypoint(project)
    if not isinstance(usage, DryvUsage):
        return []
    by_destination: dict[str, list[ActionContribution]] = defaultdict(list)
    for pack in plan.packs:
        document = load_workspace_document(
            project.workspace, f"{pack.pack_root.rstrip('/')}/dryv.pack.yaml"
        )
        if not isinstance(document, DryvPack):
            continue
        # Files follow the destination they are written to (output slots included); the
        # pack's dependencies install once, in its default destination.
        files_by_destination: dict[str, list[str]] = defaultdict(list)
        for artifact in plan.artifacts:
            if artifact.pack == pack.activation:
                files_by_destination[artifact.destination_name or pack.destination_name].append(
                    artifact.workspace_path
                )
        files_by_destination.setdefault(pack.destination_name, [])
        for destination_name, files in sorted(files_by_destination.items()):
            is_default = destination_name == pack.destination_name
            by_destination[destination_name].append(
                ActionContribution(
                    pack=pack.activation,
                    actions=document.actions,
                    choose=document.choose,
                    dependencies=(
                        document.dependencies.model_dump()
                        if is_default
                        else PackDependencies().model_dump()
                    ),
                    files=tuple(files),
                )
            )
    result: list[PublicResolvedAction] = []
    for name, contributions in sorted(by_destination.items()):
        destination = usage.destinations.code[name]
        selected: dict[str, dict[str, ActionDefinition]] = {"files": {}, "final": {}}
        for stage, action_id in usage.resolved_actions(name):
            selected[stage][action_id] = usage.resolved_action_definition(stage, action_id)
        if selected["files"] or selected["final"]:
            contributions.append(
                ActionContribution(
                    pack="usage",
                    actions=ActionSet(files=selected["files"], final=selected["final"]),
                    choose={},
                    dependencies={"runtime": {}, "dev": {}},
                    files=tuple(sorted({file for item in contributions for file in item.files})),
                )
            )
        for action in resolve_unit_actions(tuple(contributions), choices=destination.choose):
            result.append(
                PublicResolvedAction(
                    stage=action.stage,
                    id=action.id,
                    destination=name,
                    directory=destination.path,
                    origins=list(action.origins),
                    candidate=action.candidate,
                    files=list(action.files),
                    invocations=[
                        PublicActionInvocation(
                            argv=list(item.argv), scope=item.scope, optional=item.optional
                        )
                        for item in action.invocations
                    ],
                )
            )
    return result
