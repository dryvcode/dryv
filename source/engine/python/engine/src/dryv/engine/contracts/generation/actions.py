"""Typed action declarations shared by packs and Usage destinations."""

from __future__ import annotations

from typing import Annotated, Literal, Self, TypeAlias

from pydantic import ConfigDict, Field, RootModel, field_validator, model_validator

from dryv.engine.contracts.semantic.common import ContractModel

ActionId: TypeAlias = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]*$")]
FileExtension: TypeAlias = Annotated[str, Field(pattern=r"^\.[A-Za-z0-9][A-Za-z0-9.]*$")]
DependencyScope: TypeAlias = Literal["runtime", "dev"]
ActionStage: TypeAlias = Literal["files", "final"]


class ChoiceGroup(ContractModel):
    options: list[str] = Field(min_length=1)

    @field_validator("options")
    @classmethod
    def unique_options(cls, options: list[str]) -> list[str]:
        if len(options) != len(set(options)):
            raise ValueError("choice options must be unique")
        return options


class ActionCommand(ContractModel):
    run: list[str] = Field(min_length=1)
    id: str | None = None
    group: str | None = None
    optional: bool = False


class ProjectCommand(ContractModel):
    """Reusable project argv; its ID is a lookup key, not an executable choice."""

    id: ActionId
    run: list[str] = Field(min_length=1)
    group: str | None = None
    optional: bool = False

    def invocation(self) -> ActionCommand:
        return ActionCommand(run=self.run, group=self.group, optional=self.optional)


class ScopedDependencyArg(ContractModel):
    runtime: dict[str, list[str]] | None = None
    dev: dict[str, list[str]] | None = None

    @model_validator(mode="after")
    def exactly_one_scope(self) -> Self:
        if (self.runtime is None) == (self.dev is None):
            raise ValueError("dependency arg must name exactly one scope")
        return self


class DependencySpecArg(ContractModel):
    """How one dependency is written: `pinned` for a declared version, `any` for "*"."""

    pinned: str = Field(min_length=1)
    any: str = Field(min_length=1)


class RunnerDependencySpecArg(RootModel[dict[str, DependencySpecArg]]):
    """Runner-specific dependency spelling for example materialization."""

    model_config = ConfigDict(frozen=True, strict=True)

    @model_validator(mode="after")
    def validate_entries(self) -> Self:
        if not self.root:
            raise ValueError("runner dependency spec args must not be empty")
        return self


# A dependency declared with this version installs without one, using DependencySpecArg.any.
ANY_VERSION = "*"

DependencyArg: TypeAlias = str | ScopedDependencyArg | DependencySpecArg | RunnerDependencySpecArg


class ActionDependencies(ContractModel):
    args: list[DependencyArg] = Field(min_length=1)


class ActionDefinition(ContractModel):
    stage: ActionStage
    name: str | None = None
    description: str | None = None
    extensions: list[FileExtension] | None = None
    dependencies: ActionDependencies | None = None
    after: list[ActionId] = Field(default_factory=list)
    commands: list[ActionCommand | ActionId] = Field(default_factory=list)


class ActionOverride(ContractModel):
    disable: bool = False
    name: str | None = None
    description: str | None = None
    extensions: list[FileExtension] | None = None
    dependencies: ActionDependencies | None = None
    after: list[ActionId] | None = None
    commands: list[ActionCommand] | None = None


class ActionSet(ContractModel):
    files: dict[ActionId, ActionDefinition] = Field(default_factory=dict)
    final: dict[ActionId, ActionDefinition] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def normalize_flat_actions(cls, value: object) -> object:
        if value is None:
            return {}
        if not isinstance(value, dict):
            return value
        if "files" in value or "final" in value:
            grouped_value = dict(value)
            for stage in ("files", "final"):
                actions = grouped_value.get(stage)
                if not isinstance(actions, dict):
                    continue
                grouped_value[stage] = {
                    action_id: (
                        {**raw_definition, "stage": stage}
                        if isinstance(raw_definition, dict) and "stage" not in raw_definition
                        else raw_definition
                    )
                    for action_id, raw_definition in actions.items()
                }
            return grouped_value
        grouped: dict[str, dict[str, object]] = {"files": {}, "final": {}}
        for action_id, raw_definition in value.items():
            if not isinstance(raw_definition, dict):
                return value
            stage_value = raw_definition.get("stage")
            if stage_value not in ("files", "final"):
                return value
            grouped[stage_value][action_id] = raw_definition
        return grouped

    @model_validator(mode="after")
    def validate_stages(self) -> Self:
        for stage, actions in (("files", self.files), ("final", self.final)):
            if "install-dev" in actions:
                raise ValueError("install-dev is removed; use final.install with dev dependencies")
            for action_id, action in actions.items():
                if action.stage != stage:
                    raise ValueError(
                        f"action {action_id!r} declares stage {action.stage!r} "
                        f"but is stored under {stage!r}"
                    )
                if stage == "final" and action.extensions is not None:
                    raise ValueError(f"final action {action_id!r} cannot filter files")
                if stage == "final" and any(
                    "$(files)" in word
                    for cmd in action.commands
                    if isinstance(cmd, ActionCommand)
                    for word in cmd.run
                ):
                    raise ValueError(f"final action {action_id!r} cannot use $(files)")
        return self


class ActionOverrides(ContractModel):
    files: dict[ActionId, ActionOverride] = Field(default_factory=dict)
    final: dict[ActionId, ActionOverride] = Field(default_factory=dict)
