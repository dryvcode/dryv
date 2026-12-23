from __future__ import annotations

from pydantic import RootModel, field_validator

from dryv.engine.contracts.generation.context.common import ContextModel
from dryv.engine.contracts.generation.context.partitioning import TablePartitionContext
from dryv.engine.contracts.generation.packs import PackInputValue


class PackInputsContext(RootModel[dict[str, PackInputValue]]):
    """Bounded named-map whose keys come from the active pack declaration."""

    @field_validator("root")
    @classmethod
    def validate_keys(cls, value: dict[str, PackInputValue]) -> dict[str, PackInputValue]:
        if any(not key for key in value):
            raise ValueError("pack input keys must not be empty")
        return dict(sorted(value.items()))


class PackConnectionContext(ContextModel):
    driver: str
    database: str
    runtime_env: str
    extensions: list[str]
    partitioning: list[TablePartitionContext]


class ExecutionContext(ContextModel):
    document: str
    schema_document: str
    record_schema_document: str
    digest: str


class CustomImplementationContext(ContextModel):
    operation: str
    module: str
    symbol: str


class DatabaseObjectsContext(ContextModel):
    document: str
    digest: str
    schema_document: str
    implementations: list[CustomImplementationContext]


class PackContext(ContextModel):
    delivery: ExecutionContext | None = None
    database: DatabaseObjectsContext | None = None
    execution: ExecutionContext | None = None
    connection: PackConnectionContext | None
    store: str | None
    inputs: PackInputsContext
