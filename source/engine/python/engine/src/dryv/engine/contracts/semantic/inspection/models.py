from __future__ import annotations

from typing import Literal, TypeAlias

from pydantic import Field

from dryv.engine.contracts.semantic.foundation.common import ContractModel
from dryv.engine.contracts.semantic.foundation.refs import ApplicationRef, GroupRef, PolicyRef

DependencyReason: TypeAlias = Literal[
    "type",
    "extends",
    "projection",
    "lineage",
    "source",
    "binding",
    "policy",
    "failure",
    "event",
    "listener",
    "operation",
    "transition",
    "workflow",
    "storage",
    "facet",
    "composition",
]


class Dependency(ContractModel):
    source: str = Field(min_length=1)
    target: str = Field(min_length=1)
    reason: DependencyReason


class ProjectionLineage(ContractModel):
    field: str = Field(min_length=1)
    source: str = Field(min_length=1)


class GroupScopeInspection(ContractModel):
    group: GroupRef
    parent: GroupRef | None = None
    description: str | None = None
    policies: list[PolicyRef] = Field(default_factory=list)
    http_root: str | None = None
    lineage: list[GroupRef] = Field(default_factory=list)
    effective_policies: list[PolicyRef] = Field(default_factory=list)
    effective_http_root: str | None = None


class ApplicationScopeInspection(ContractModel):
    application: ApplicationRef
    description: str | None = None
    group: GroupRef | None = None
    effective_policies: list[PolicyRef] = Field(default_factory=list)
    effective_http_root: str | None = None


class IRInspection(ContractModel):
    dependencies: list[Dependency] = Field(default_factory=list)
    lineage: list[ProjectionLineage] = Field(default_factory=list)
    group_scopes: list[GroupScopeInspection] = Field(default_factory=list)
    application_scopes: list[ApplicationScopeInspection] = Field(default_factory=list)
