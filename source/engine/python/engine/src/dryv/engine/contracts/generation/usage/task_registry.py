"""Typed shape of the ``dryv.task.yaml`` task registry; mirrors ``dryv.task.schema.json``."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator

from dryv.engine.contracts.semantic.common import ContractModel

from .document import CheckpointSettings


class TaskRegistryEntry(ContractModel):
    path: str
    id: str | None
    title: str
    type: str = Field(min_length=1)
    tags: list[str]
    sha256: str = Field(pattern=r"^[A-Fa-f0-9]{64}$")
    size: int = Field(ge=0, le=1_000_000)
    updatedAt: datetime = Field(strict=False)

    @field_validator("path")
    @classmethod
    def portable(cls, value: str) -> str:
        return CheckpointSettings.portable_path(value)

    @field_validator("tags")
    @classmethod
    def unique_tags(cls, values: list[str]) -> list[str]:
        if any(not tag for tag in values) or len(set(values)) != len(values):
            raise ValueError("tags must be unique and non-empty")
        return values


class TaskRegistrySync(ContractModel):
    workspaceId: str | None = None
    revision: int | None = Field(default=None, ge=0)


class TaskRegistry(ContractModel):
    version: Literal[1]
    sync: TaskRegistrySync | None = None
    entries: list[TaskRegistryEntry]
