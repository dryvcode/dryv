from __future__ import annotations

from pathlib import PurePosixPath
from typing import Literal

from pydantic import Field, field_validator, model_validator

from dryv.engine.contracts.generation.packs.common import ContextKey
from dryv.engine.contracts.generation.packs.slots import SlotName
from dryv.engine.contracts.generation.packs.templates import (
    OutputDefinition,
    validate_planning_text,
)
from dryv.engine.contracts.semantic.common import ContractModel
from dryv.engine.contracts.semantic.foundation.refs import OperationRef, PolicyRef, StoreRef

from .build import CodeDestinationRef, ImportAddressing
from .common import AuthoringSourceRef, UsageReference, UsageValue

__all__ = [
    "ActivationFilter",
    "AuthoringSourceRef",
    "OutputOverrideDefinition",
    "PackActivation",
    "PackActivationRef",
    "PackActivationSource",
    "PackSourceRef",
    "UsageReference",
]


class PackSourceRef(UsageReference):
    expected_prefix = "#/sources/packs/"


class PackActivationSource(PackSourceRef):
    path: str = Field(min_length=1)

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: str) -> str:
        if (
            "\\" in value
            or PurePosixPath(value).is_absolute()
            or ".." in PurePosixPath(value).parts
        ):
            raise ValueError(
                "pack source path must be portable and relative to its source collection"
            )
        return value


class PackActivationRef(UsageReference):
    expected_prefix = "#/packs/"

    @property
    def name(self) -> str:
        return self.ref.removeprefix("#/packs/")


class OutputOverrideDefinition(ContractModel):
    name: str | None = None
    path: list[str] | None = None
    symbol: str | None = None
    symbols: dict[ContextKey, str] | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_planning_text(value, path_segment=True)

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("output override path must contain at least one segment")
        return [validate_planning_text(segment, path_segment=True) for segment in value]

    @field_validator("symbol")
    @classmethod
    def validate_symbol(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_planning_text(value)

    @field_validator("symbols")
    @classmethod
    def validate_symbols(cls, value: dict[ContextKey, str] | None) -> dict[ContextKey, str] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("output override symbols must contain at least one symbol")
        return {key: validate_planning_text(symbol) for key, symbol in value.items()}

    @model_validator(mode="after")
    def validate_shape(self) -> OutputOverrideDefinition:
        if self.name is None and self.path is None and self.symbol is None and self.symbols is None:
            raise ValueError("output override must define at least one field")
        if self.symbol is not None and self.symbols is not None:
            raise ValueError("output override symbol and symbols are mutually exclusive")
        return self

    def apply_to(self, base: OutputDefinition | None) -> OutputDefinition:
        return OutputDefinition.model_construct(
            **((base.model_dump() if base is not None else {}) | self.model_dump(exclude_none=True))
        )


class OperationImplementationBinding(ContractModel):
    role: Literal["provider", "query", "rank", "service"] | None = None
    provided: bool = False
    operation: OperationRef
    target: Literal["application", "function", "procedure"] = "application"
    module: str | None = Field(default=None, min_length=1)
    symbol: str | None = Field(default=None, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    namespace: str | None = Field(default=None, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    name: str | None = Field(default=None, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")

    @model_validator(mode="after")
    def placement(self) -> OperationImplementationBinding:
        if self.role and (self.target != "application" or self.module is not None):
            raise ValueError(
                "typed extensions require a single application binding without a module"
            )
        if self.target == "application":
            if self.provided:
                raise ValueError("provided is reserved for explicit native custom implementations")
            if (self.module is None) != (self.symbol is None):
                raise ValueError("custom application bindings require both module and symbol")
            if self.module is not None and (
                self.module.startswith((".", "/"))
                or ".." in self.module.split("/")
                or "\\" in self.module
            ):
                raise ValueError("custom modules use package imports or root aliases")
            if self.namespace is not None or self.name is not None:
                raise ValueError("application bindings cannot name native routines")
        elif (
            self.name is None
            or self.namespace is None
            or self.module is not None
            or self.symbol is not None
        ):
            raise ValueError(
                "native bindings require namespace and name without application source"
            )
        return self


class ActivationFilter(ContractModel):
    """Declarations of an application, named by an activation's `select` or `exclude`.

    Every key written must hold, and any one of a key's values satisfies it. `group` names the
    project's own groups and exists only in project usage, never in a pack manifest.
    """

    role: list[str] = Field(default_factory=list)
    facet: list[Literal["http", "websocket", "rpc", "schedule", "storage"]] = Field(
        default_factory=list
    )
    tags: list[str] = Field(default_factory=list)
    group: list[str] = Field(default_factory=list)
    feature: list[str] = Field(default_factory=list)
    scope: list[str] = Field(default_factory=list)

    @field_validator("role", "facet", "tags", "group", "feature", "scope", mode="before")
    @classmethod
    def one_or_many(cls, value: object) -> object:
        return [value] if isinstance(value, str) else value

    @model_validator(mode="after")
    def names_something(self) -> ActivationFilter:
        if not (self.role or self.facet or self.tags or self.group or self.feature or self.scope):
            raise ValueError("name a role, facet, tags or group")
        return self


class PackActivation(ContractModel):
    production: bool = False
    policy_providers: list[PolicyRef] = Field(default_factory=list)
    implementations: list[OperationImplementationBinding] = Field(default_factory=list)
    store: StoreRef | None = None
    operations: Literal["provided", "consumed", "all"] = "provided"
    select: ActivationFilter | None = None
    exclude: ActivationFilter | None = None
    source: PackActivationSource
    destination: CodeDestinationRef
    enabled: bool = True
    authoring: AuthoringSourceRef | None = None
    """Which declared authoring source this pack consumes; the project activation otherwise."""
    destinations: dict[str, CodeDestinationRef] = Field(default_factory=dict)
    inputs: dict[str, UsageValue] = Field(default_factory=dict)
    outputs: dict[str, OutputOverrideDefinition] = Field(default_factory=dict)
    imports: ImportAddressing | None = None
    """This pack's own import alias (for example ``@gen/``); overrides the destination's."""
    bind: dict[SlotName, PackActivationRef] = Field(default_factory=dict)
    """Which activated pack fills each slot this pack needs (decision 0014)."""
