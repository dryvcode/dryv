"""Typed project execution and interpreter reports."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from dryv.author.contracts import AuthorState


class EnvironmentStatus(StrEnum):
    READY = "READY"
    RUNTIME_MISSING = "RUNTIME_MISSING"
    RUNTIME_INCOMPATIBLE = "RUNTIME_INCOMPATIBLE"
    SDK_MISSING = "SDK_MISSING"
    SDK_INCOMPATIBLE = "SDK_INCOMPATIBLE"
    ENTRYPOINT_MISSING = "ENTRYPOINT_MISSING"


@dataclass(frozen=True, slots=True)
class PythonEnvironmentReport:
    status: EnvironmentStatus
    python_executable: str
    python_version: str
    project_root: str
    entrypoint: str
    virtual_environment: str | None
    author_version: str
    author_representation: str
    message: str | None = None


@dataclass(frozen=True, slots=True)
class CapturedAuthor:
    state: AuthorState
    author_version: str
    author_representation: str
    python_executable: str


@dataclass(frozen=True, slots=True)
class EnvironmentProbe:
    python_executable: str
    python_version: str
    author_version: str
    author_representation: str
    project_root: str
    virtual_environment: str | None
