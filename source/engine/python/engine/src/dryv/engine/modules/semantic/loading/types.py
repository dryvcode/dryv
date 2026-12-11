from __future__ import annotations

from enum import StrEnum
from typing import TypeAlias

from dryv.engine.contracts.generation import DryvExample
from dryv.engine.contracts.generation.packs import DryvPack
from dryv.engine.contracts.generation.usage import DryvUsage
from dryv.engine.contracts.semantic import DryvIR


class DocumentFormat(StrEnum):
    """Supported serialized Dryv document formats."""

    YAML = "yaml"
    JSON = "json"
    JSONL = "jsonl"


class DocumentFamily(StrEnum):
    """Top-level Dryv document families."""

    IR = "ir"
    PACK = "pack"
    EXAMPLE = "example"
    USAGE = "usage"
    UNKNOWN = "unknown"


LoadedDocument: TypeAlias = DryvIR | DryvPack | DryvExample | DryvUsage
