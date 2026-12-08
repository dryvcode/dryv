from __future__ import annotations

from .common import ContextModel, NameContext


class PartitionLiteralContext(ContextModel):
    kind: str
    text: str


class PartitionBoundContext(ContextModel):
    kind: str
    values: list[PartitionLiteralContext]
    lower: list[PartitionLiteralContext]
    upper: list[PartitionLiteralContext]
    modulus: int | None
    remainder: int | None


class PartitionContext(ContextModel):
    parent: str
    name: str
    bound: PartitionBoundContext
    strategy: str | None
    keys: list[NameContext]
    depth: int


class TablePartitionContext(ContextModel):
    schema_ref: str
    namespace: str
    table: str
    strategy: str
    keys: list[NameContext]
    partitions: list[PartitionContext]
