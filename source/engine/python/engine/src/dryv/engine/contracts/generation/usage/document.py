from __future__ import annotations

from typing import Literal, Self

from pydantic import Field, field_validator, model_validator

from dryv.engine.contracts.generation.actions import (
    ActionCommand,
    ActionDefinition,
    ActionSet,
    ProjectCommand,
)
from dryv.engine.contracts.semantic.common import ContractModel
from dryv.engine.contracts.semantic.foundation.refs import ApplicationRef

from .build import BuildSettings, DestinationSet, IRDestinationRef
from .packs import AuthoringSourceRef, PackActivation, PackActivationRef, PackActivationSource
from .sources import UsageSource, UsageSources


class AuthoringActivation(ContractModel):
    source: AuthoringSourceRef
    destination: IRDestinationRef | None = None


class WorkspaceSettings(ContractModel):
    path: str = "dryv"

    @field_validator("path")
    @classmethod
    def portable_path(cls, value: str) -> str:
        if (
            not value
            or value.strip() != value
            or "\\" in value
            or "\0" in value
            or (len(value) > 1 and value[1] == ":")
            or any(part in {"", ".", ".."} for part in value.split("/"))
        ):
            raise ValueError(
                "workspace.path must be a contained portable project-relative directory"
            )
        return value


class ProjectTemplateServer(ContractModel):
    url: str
    command: list[str] = Field(default_factory=list)

    @field_validator("url")
    @classmethod
    def http_url(cls, value: str) -> str:
        from urllib.parse import urlsplit

        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("server URL must be an absolute http/https URL")
        if parsed.username or parsed.password:
            raise ValueError("server URL must not contain credentials")
        try:
            _ = parsed.port
        except ValueError as error:
            raise ValueError("invalid server URL port") from error
        return value

    @field_validator("command")
    @classmethod
    def nonempty_argv(cls, values: list[str]) -> list[str]:
        if any(not value.strip() for value in values):
            raise ValueError("server command must contain non-empty arguments")
        return values


class ProjectServers(ContractModel):
    api: str | None = None
    templates: dict[str, ProjectTemplateServer] = Field(default_factory=dict)

    @field_validator("api")
    @classmethod
    def http_url(cls, value: str | None) -> str | None:
        return None if value is None else ProjectTemplateServer.http_url(value)

    @field_validator("templates")
    @classmethod
    def server_names(
        cls, values: dict[str, ProjectTemplateServer]
    ) -> dict[str, ProjectTemplateServer]:
        import re

        if any(not re.fullmatch(r"[a-z][a-z0-9-]*", name) for name in values):
            raise ValueError("Template Server names must be lower kebab-case")
        return values


class CheckpointSettings(ContractModel):
    storage: Literal["local", "repository"] = "local"
    path: str = "dryv/.dryv/checkpoints"
    track: list[str] = Field(default_factory=list)

    @field_validator("path")
    @classmethod
    def portable_path(cls, value: str) -> str:
        from pathlib import PurePosixPath

        if (
            not value
            or PurePosixPath(value).is_absolute()
            or "\\" in value
            or (len(value) > 1 and value[1] == ":")
            or any(part in {"", ".", ".."} for part in value.split("/"))
        ):
            raise ValueError("checkpoint paths must be portable and project-relative")
        return value

    @field_validator("track")
    @classmethod
    def portable_tracking(cls, values: list[str]) -> list[str]:
        return [cls.portable_path(value) for value in values]


class MigrationSettings(ContractModel):
    pack: PackActivationSource
    directory: str = "dryv/migrations"

    @field_validator("directory")
    @classmethod
    def portable_directory(cls, value: str) -> str:
        return CheckpointSettings.portable_path(value)


class StoreConnection(ContractModel):
    driver: str = Field(default="postgresql", pattern=r"^[a-z][a-z0-9_-]*$")
    database: str = Field(min_length=1)
    runtime_env: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    admin_env: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")


class TasksSync(ContractModel):
    enabled: bool = False
    ignore: list[str] = Field(default_factory=list)


class TasksGit(ContractModel):
    track: bool = False


class TasksIdentity(ContractModel):
    name: str | None = Field(default=None, min_length=1)


class TasksQuality(ContractModel):
    mode: Literal["reject", "warn", "off"] | None = None
    minTaskWords: int | None = Field(default=None, ge=0)
    minChecklistItems: int | None = Field(default=None, ge=0)
    minGroupDocWords: int | None = Field(default=None, ge=0)


class TasksOrganization(ContractModel):
    weekStart: int | None = Field(default=None, ge=1, le=7)
    autoArchiveAfterDays: int | None = Field(default=None, ge=0)


class TasksTracking(ContractModel):
    enabled: bool | None = None


class TasksSettings(ContractModel):
    """Optional task workspace settings for clients; the engine never reads them."""

    workspace: str = "tasks"
    idPrefix: str | None = Field(default=None, pattern=r"^[A-Za-z][A-Za-z0-9_-]*$")
    documents: list[str] = Field(default_factory=list)
    identity: TasksIdentity | None = None
    quality: TasksQuality | None = None
    organization: TasksOrganization | None = None
    tracking: TasksTracking | None = None
    sync: TasksSync = Field(default_factory=TasksSync)
    git: TasksGit = Field(default_factory=TasksGit)

    @field_validator("workspace", "documents", mode="after")
    @classmethod
    def project_relative(cls, value: str | list[str]) -> str | list[str]:
        for item in [value] if isinstance(value, str) else value:
            CheckpointSettings.portable_path(item)
        return value


class ApplicationActivation(ContractModel):
    authoring: AuthoringSourceRef
    application: ApplicationRef
    packs: list[PackActivationRef] = Field(default_factory=list)


class DryvUsage(ContractModel):
    """Canonical Dryv project-usage document."""

    version: Literal["dryv/v1alpha1"]
    workspace: WorkspaceSettings = Field(default_factory=WorkspaceSettings)
    servers: ProjectServers = Field(default_factory=ProjectServers)
    ignore: list[str] = Field(default_factory=list)
    sources: UsageSources
    commands: list[ProjectCommand] = Field(default_factory=list)
    actions: ActionSet = Field(default_factory=ActionSet)
    destinations: DestinationSet
    authoring: AuthoringActivation
    migrations: MigrationSettings | None = None
    checkpoints: CheckpointSettings = Field(default_factory=CheckpointSettings)
    stores: dict[str, StoreConnection] = Field(default_factory=dict)
    applications: dict[str, ApplicationActivation] = Field(default_factory=dict)
    packs: dict[str, PackActivation] = Field(default_factory=dict)
    build: BuildSettings = Field(default_factory=BuildSettings)
    tasks: TasksSettings | None = None

    @field_validator("ignore")
    @classmethod
    def ignore_patterns(cls, values: list[str]) -> list[str]:
        if any(not value.strip() for value in values):
            raise ValueError("ignore patterns must not be empty")
        return values

    @model_validator(mode="after")
    def tooling_defaults(self) -> Self:
        checkpoints = self.checkpoints
        migrations = self.migrations
        if "path" not in checkpoints.model_fields_set:
            checkpoints = checkpoints.model_copy(
                update={"path": f"{self.workspace.path}/.dryv/checkpoints"}
            )
        if migrations is not None and "directory" not in migrations.model_fields_set:
            migrations = migrations.model_copy(
                update={"directory": f"{self.workspace.path}/migrations"}
            )
        object.__setattr__(self, "checkpoints", checkpoints)
        object.__setattr__(self, "migrations", migrations)
        return self

    @model_validator(mode="after")
    def validate_commands(self) -> Self:
        names = [command.id for command in self.commands]
        if len(names) != len(set(names)):
            raise ValueError("project commands must use unique IDs")
        # Resolve every declaration, including actions not currently selected by a destination.
        resolved = {
            stage: {name: self.resolved_action_definition(stage, name) for name in definitions}
            for stage, definitions in (("files", self.actions.files), ("final", self.actions.final))
        }
        ActionSet(files=resolved["files"], final=resolved["final"])
        return self

    def resolved_action_definition(self, stage: str, name: str) -> ActionDefinition:
        definition = (self.actions.files if stage == "files" else self.actions.final)[name]
        registry = {command.id: command for command in self.commands}
        commands: list[ActionCommand] = []
        for command in definition.commands:
            if isinstance(command, str):
                declared = registry.get(command)
                if declared is None:
                    raise ValueError(f"action {name!r} references unknown command {command!r}")
                commands.append(declared.invocation())
            else:
                commands.append(command)
        return definition.model_copy(update={"commands": commands})

    @model_validator(mode="after")
    def validate_references(self) -> Self:
        source_name = self.authoring.source.ref.removeprefix("#/sources/authoring/")
        if source_name not in self.sources.authoring:
            raise ValueError(f"authoring source {source_name!r} is not declared")
        if self.authoring.destination is not None:
            name = self.authoring.destination.ref.removeprefix("#/destinations/ir/")
            if name not in self.destinations.ir:
                raise ValueError(f"IR destination {name!r} is not declared")
        bound_sources: dict[str, str] = {}
        for destination_name, ir_destination in self.destinations.ir.items():
            if ir_destination.authoring is None:
                continue
            authoring_name = ir_destination.authoring.name
            if authoring_name not in self.sources.authoring:
                raise ValueError(
                    f"IR destination {destination_name!r} references "
                    f"undeclared authoring source {authoring_name!r}"
                )
            if authoring_name in bound_sources:
                raise ValueError(
                    f"authoring source {authoring_name!r} is bound to more than one "
                    f"IR destination ({bound_sources[authoring_name]!r} and {destination_name!r})"
                )
            bound_sources[authoring_name] = destination_name
        for activation_name, activation in self.packs.items():
            if (
                activation.authoring is not None
                and activation.authoring.name not in self.sources.authoring
            ):
                raise ValueError(
                    f"pack {activation_name!r} references undeclared "
                    f"authoring source {activation.authoring.name!r}"
                )
            source = activation.source.ref.removeprefix("#/sources/packs/")
            if source not in self.sources.packs:
                raise ValueError(
                    f"pack {activation_name!r} references undeclared source {source!r}"
                )
            for destination in (activation.destination, *activation.destinations.values()):
                name = destination.ref.removeprefix("#/destinations/")
                if name not in self.destinations.code:
                    raise ValueError(
                        f"pack {activation_name!r} references undeclared code destination {name!r}"
                    )
        app_packs: set[str] = set()
        for name, app in self.applications.items():
            if app.authoring.name not in self.sources.authoring:
                raise ValueError(f"application {name!r} selects an undefined authoring source")
            for pack in app.packs:
                if pack.name not in self.packs or pack.name in app_packs:
                    raise ValueError(
                        f"application {name!r} selects an undefined or multiply-owned pack {pack.name!r}"
                    )
                pack_source = self.packs[pack.name].authoring
                if pack_source is not None and pack_source.name != app.authoring.name:
                    raise ValueError(
                        f"application {name!r} and pack {pack.name!r} select different authoring sources"
                    )
                app_packs.add(pack.name)
        for name in self.destinations.code:
            self.resolved_actions(name)
        return self

    def resolved_actions(self, destination_name: str) -> tuple[tuple[str, str], ...]:
        result: list[tuple[str, str]] = []
        for selection in self.destinations.code[destination_name].actions:
            _, _, action_id = selection.ref.split("/")
            stages = [
                stage for stage in ("files", "final") if action_id in getattr(self.actions, stage)
            ]
            if len(stages) != 1:
                reason = "ambiguous" if stages else "unknown"
                raise ValueError(
                    f"destination {destination_name!r} references {reason} action {selection.ref!r}"
                )
            stage = stages[0]
            key = (stage, action_id)
            if key in result:
                raise ValueError(
                    f"destination {destination_name!r} selects duplicate action {action_id!r}"
                )
            result.append(key)
        return tuple(result)

    @property
    def authoring_source(self) -> UsageSource:
        return self.sources.authoring[self.authoring_source_name]

    @property
    def authoring_source_name(self) -> str:
        """The project-level active authoring source's declared name."""
        return self.authoring.source.name

    def application_for_pack(self, pack_name: str) -> ApplicationActivation | None:
        return next(
            (
                app
                for app in self.applications.values()
                if any(pack.name == pack_name for pack in app.packs)
            ),
            None,
        )

    def active_pack_names(self) -> set[str]:
        selection = self.build.selection
        unknown_apps = set(selection.apps) - self.applications.keys()
        unknown_packs = set(selection.packs) - self.packs.keys()
        unknown_stores = set(selection.stores) - self.stores.keys()
        if unknown_apps or unknown_packs or unknown_stores:
            raise ValueError(
                f"unknown selection: applications={sorted(unknown_apps)}, packs={sorted(unknown_packs)}, stores={sorted(unknown_stores)}"
            )
        selected = {name for name, pack in self.packs.items() if pack.enabled}
        if selection.apps:
            selected &= {
                pack.name for name in selection.apps for pack in self.applications[name].packs
            }
        if selection.packs:
            selected &= set(selection.packs)
        if selection.stores:
            selected = {
                name
                for name in selected
                if (store := self.packs[name].store) is not None
                and store.ref.removeprefix("#/stores/") in selection.stores
            }
        if not selected and (selection.apps or selection.packs or selection.stores):
            raise ValueError("selection matches no enabled pack activations")
        return selected

    def pack_authoring_source_name(self, activation: PackActivation) -> str:
        """The declared authoring source name a pack activation consumes."""
        app = next(
            (
                self.application_for_pack(name)
                for name, pack in self.packs.items()
                if pack is activation and self.application_for_pack(name) is not None
            ),
            None,
        )
        if app is not None:
            return app.authoring.name
        if activation.authoring is not None:
            return activation.authoring.name
        return self.authoring_source_name

    def referenced_authoring_sources(self) -> dict[str, UsageSource]:
        """Every authoring source a build consumes: the activation's, then pack-selected ones."""
        active = self.active_pack_names()
        names = sorted({self.pack_authoring_source_name(self.packs[name]) for name in active})
        if not (
            self.build.selection.apps or self.build.selection.packs or self.build.selection.stores
        ):
            names.insert(0, self.authoring_source_name)
        result: dict[str, UsageSource] = {}
        for name in names:
            if name not in result:
                result[name] = self.sources.authoring[name]
        return result
