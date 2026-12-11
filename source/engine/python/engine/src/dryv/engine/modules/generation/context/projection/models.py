from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Literal, TypeAlias

from pydantic import JsonValue

from dryv.engine.contracts.generation.templates import RendererContext

ProjectedScalarValue: TypeAlias = str | int | float | bool


@dataclass(frozen=True, slots=True)
class ProjectedNull:
    """Requested optional value that is semantically absent."""


@dataclass(frozen=True, slots=True)
class ProjectedScalar:
    value: ProjectedScalarValue


@dataclass(frozen=True, slots=True)
class ProjectedField:
    name: str
    value: ProjectedValue

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("projected field name must not be empty")


@dataclass(frozen=True, slots=True)
class ProjectedObject:
    fields: tuple[ProjectedField, ...] = ()

    def __post_init__(self) -> None:
        names = tuple(field.name for field in self.fields)
        if names != tuple(sorted(set(names))):
            raise ValueError("projected object fields must be unique and lexically sorted")


@dataclass(frozen=True, slots=True)
class ProjectedCollection:
    items: tuple[ProjectedValue, ...] = ()


ProjectedValue: TypeAlias = ProjectedNull | ProjectedScalar | ProjectedObject | ProjectedCollection

ContextProvenance: TypeAlias = Literal[
    "semantic",
    "semantic-derived",
    "planning",
    "scope-metadata",
    "presentation",
]


@dataclass(frozen=True, slots=True)
class ProjectedPathEvidence:
    path: str
    provider: str
    provenance: ContextProvenance
    semantic_refs: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ContextProjectionResult:
    context: RendererContext
    requested_paths: tuple[str, ...]
    materialized_paths: tuple[str, ...]
    omitted_roots: tuple[str, ...]
    evidence: tuple[ProjectedPathEvidence, ...]
    cache_hits: int
    cache_misses: int
    _context_digest: str | None = field(default=None, init=False, repr=False, compare=False)

    def context_digest(self) -> str:
        """sha256 of the canonical JSON of the context, computed once (the result is immutable)."""
        digest = self._context_digest
        if digest is None:
            content = json.dumps(
                self.context.model_dump(mode="json"),
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            )
            digest = f"sha256:{hashlib.sha256(content.encode('utf-8')).hexdigest()}"
            object.__setattr__(self, "_context_digest", digest)
        return digest


def to_json_value(value: ProjectedValue) -> JsonValue:
    if isinstance(value, ProjectedNull):
        return None
    if isinstance(value, ProjectedScalar):
        return value.value
    if isinstance(value, ProjectedCollection):
        return [to_json_value(item) for item in value.items]
    return {field.name: to_json_value(field.value) for field in value.fields}


def object_to_json(value: ProjectedObject) -> dict[str, JsonValue]:
    return {field.name: to_json_value(field.value) for field in value.fields}
