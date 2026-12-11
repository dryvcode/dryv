"""Typed registry contracts. These mirror the descriptor the packs repository publishes."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True, frozen=True)


class PackSource(_Model):
    repository: str = Field(min_length=1)
    ref: str = Field(min_length=1)
    root: str = Field(min_length=1)


class PackBundle(_Model):
    key: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    bytes: int = Field(ge=0)


class PackFile(_Model):
    path: str = Field(min_length=1)
    size: int = Field(ge=0)
    viewable: bool


class PackDescriptor(_Model):
    """What the packs repository publishes for one pack at one commit."""

    files: list[PackFile] = Field(default_factory=list)

    id: str = Field(pattern=r"^(inject|unit)/[a-z0-9-]+/[a-z0-9-]+$")
    key: str = Field(min_length=1)
    title: str = Field(min_length=1)
    version: str = Field(min_length=1)
    summary: str | None
    purpose: str = Field(min_length=1)
    layout: Literal["inject", "unit"]
    languages: list[str]
    frameworks: list[str]
    tags: list[str]
    provides: list[str]
    needs: list[str]
    source: PackSource
    path: str = Field(min_length=1)
    description: str | None
    readme: str = Field(min_length=1)
    changelog: str | None
    commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    bundle: PackBundle
    published_at: str = Field(alias="publishedAt", min_length=1)
