"""Backend-neutral desired objects referencing existing read and operation plans."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from dryv.engine.contracts.generation.context.persistence import (
    PersistencePlan,
    SchemaPlan,
    StorageHookPlan,
)
from dryv.engine.contracts.semantic.foundation.common import ContractModel


class StoredViewPlan(ContractModel):
    id: str
    namespace: str
    name: str
    materialized: bool = False
    read: PersistencePlan
    dependencies: list[str] = Field(default_factory=list)


class StoredRoutinePlan(ContractModel):
    provided: bool = False
    id: str
    namespace: str
    name: str
    kind: Literal["function", "procedure"]
    operation: PersistencePlan
    dependencies: list[str] = Field(default_factory=list)


class StoredHookPlan(ContractModel):
    id: str
    schema_: SchemaPlan = Field(validation_alias="schema", serialization_alias="schema")
    hook: StorageHookPlan


class CustomImplementationPlan(ContractModel):
    operation: str
    module: str
    symbol: str


class DatabaseObjectsPlan(ContractModel):
    collections: list[CollectionPlan] = Field(default_factory=list)
    implementations: list[CustomImplementationPlan] = Field(default_factory=list)
    hooks: list[StoredHookPlan] = Field(default_factory=list)
    store: str
    backend: str
    views: list[StoredViewPlan] = Field(default_factory=list)
    routines: list[StoredRoutinePlan] = Field(default_factory=list)


class CollectionIndexPlan(ContractModel):
    name: str
    fields: list[str]
    unique: bool = False


class CollectionPlan(ContractModel):
    id: str
    name: str
    schema_: SchemaPlan = Field(validation_alias="schema", serialization_alias="schema")
    primary_key: list[str]
    indexes: list[CollectionIndexPlan]


DatabaseObjectsPlan.model_rebuild()
