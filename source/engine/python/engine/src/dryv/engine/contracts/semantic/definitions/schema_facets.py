"""The storage facet of a Schema: its name, key, indexes, lookups and constraints."""

from __future__ import annotations

from typing import ClassVar, Literal, TypeAlias

from pydantic import Field, field_validator, model_validator

from dryv.engine.contracts.semantic.foundation.common import ContractModel, RoledMetadata
from dryv.engine.contracts.semantic.foundation.refs import StoreRef
from dryv.engine.contracts.semantic.foundation.roles import SCHEMA_ROLES

from .hooks import StorageHook
from .partitioning import PostgresPartitioning
from .schema_storage import (
    SchemaStorageConstraint,
    SchemaStorageIndex,
    SchemaStorageLookup,
)

StorageKind: TypeAlias = Literal["persistent", "volatile"]


class SchemaStorage(RoledMetadata):
    """Storage facet. Abstract Schemas may contribute rules without identity."""

    # A facet describes a schema, so it takes the schema's role words.
    role_words: ClassVar[frozenset[str]] = SCHEMA_ROLES

    hooks: list[StorageHook] = Field(default_factory=list)

    name: str | None = Field(default=None, min_length=1)
    renamed_from: str | None = Field(default=None, min_length=1)
    """The table name this storage had before, so that its rows move to the current name."""
    store: StoreRef | None = None
    namespace: str | None = Field(default=None, pattern=r"^[A-Za-z][A-Za-z0-9_]*$")
    """Logical storage namespace, such as a database schema. Defaults from the owning group."""
    partitioning: PostgresPartitioning | None = None
    kind: StorageKind = "persistent"
    primary_key: list[str] | None = Field(default=None, min_length=1)
    indexes: list[SchemaStorageIndex] | None = None
    lookups: list[SchemaStorageLookup] | None = None
    constraints: list[SchemaStorageConstraint] | None = None

    @model_validator(mode="after")
    def validate_rename(self) -> SchemaStorage:
        if self.renamed_from is not None and self.renamed_from == self.name:
            raise ValueError("storage renamed_from must differ from name")
        return self

    @field_validator("constraints")
    @classmethod
    def validate_constraints(
        cls, value: list[SchemaStorageConstraint] | None
    ) -> list[SchemaStorageConstraint] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("storage constraints must be omitted when empty")
        names = [item.name for item in value]
        if len(set(names)) != len(names):
            raise ValueError("schema storage constraint names must be unique")
        return value

    @field_validator("primary_key")
    @classmethod
    def validate_primary_key(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        if any(not field for field in value):
            raise ValueError("primary key fields must not be empty")
        if len(set(value)) != len(value):
            raise ValueError("primary key fields must be unique")
        return value

    @field_validator("lookups")
    @classmethod
    def validate_lookups(
        cls, value: list[SchemaStorageLookup] | None
    ) -> list[SchemaStorageLookup] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("storage lookups must be omitted when empty")
        signatures = [item.signature() for item in value]
        if len(set(signatures)) != len(signatures):
            raise ValueError("schema storage lookups must be unique")
        return value

    @field_validator("indexes")
    @classmethod
    def validate_indexes(
        cls, value: list[SchemaStorageIndex] | None
    ) -> list[SchemaStorageIndex] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("storage indexes must be omitted when empty")
        names = [index.name for index in value if index.name is not None]
        if len(set(names)) != len(names):
            raise ValueError("schema storage index names must be unique")
        signatures = [index.signature() for index in value]
        if len(set(signatures)) != len(signatures):
            raise ValueError("schema storage indexes must be unique")
        return value


class SchemaFacets(ContractModel):
    storage: SchemaStorage | None = None

    @model_validator(mode="after")
    def validate_shape(self) -> SchemaFacets:
        if self.storage is None:
            raise ValueError("facets requires at least one semantic facet")
        return self
