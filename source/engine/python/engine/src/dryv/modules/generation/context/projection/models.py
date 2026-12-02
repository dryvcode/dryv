from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, TypeAlias

from pydantic import JsonValue

from dryv.contracts.generation.templates import RendererContext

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
