"""Typed contracts for decoded Dryv resource transport bundles."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal, TypeAlias

RESOURCE_BUNDLE_VERSION = "dryv.resource-bundle/v1alpha1"
RESOURCE_BUNDLE_MEDIA_TYPE = "application/vnd.dryv.resource-bundle+zip"
RESOURCE_BUNDLE_MANIFEST_PATH = "dryv.bundle.json"

_SHA256 = re.compile(r"^sha256:[0-9a-f]{64}$")


def _require_text(value: str, field: str) -> None:
    if not value.strip():
        raise ValueError(f"{field} must not be empty")


def _require_digest(value: str, field: str) -> None:
    if _SHA256.fullmatch(value) is None:
        raise ValueError(f"{field} must be a lowercase sha256 digest")


def _require_resource_path(value: str, field: str) -> None:
    _require_text(value, field)
    if "\0" in value:
        raise ValueError(f"{field} must not contain NUL")
    if "\\" in value:
        raise ValueError(f"{field} must use '/' separators")
    if value.startswith("/"):
        raise ValueError(f"{field} must be relative")
    parts = value.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError(f"{field} must be a canonical relative path")


@dataclass(frozen=True, slots=True)
class ResourceBundleFile:
    path: str
    archive_path: str
    kind: Literal["text", "binary"]
    sha256: str
    size: int

    def __post_init__(self) -> None:
        _require_resource_path(self.path, "resource file path")
        expected = f"files/{self.path}"
        if self.archive_path != expected:
            raise ValueError(f"archivePath must be {expected!r}")
        _require_digest(self.sha256, "resource file sha256")
        if self.size < 0:
            raise ValueError("resource file size must be non-negative")


@dataclass(frozen=True, slots=True)
class LocalPackProvenance:
    provider: Literal["client.local"]
    path: str
    content_digest: str

    def __post_init__(self) -> None:
        _require_text(self.path, "local provenance path")
        _require_digest(self.content_digest, "local provenance contentDigest")


@dataclass(frozen=True, slots=True)
class GitPackProvenance:
    provider: Literal["client.git-native"]
    repository: str
    requested_revision: str | None
    resolved_revision: str
    path: str | None
    content_digest: str

    def __post_init__(self) -> None:
        _require_text(self.repository, "git provenance repository")
        if self.requested_revision is not None:
            _require_text(self.requested_revision, "git provenance requestedRevision")
        _require_text(self.resolved_revision, "git provenance resolvedRevision")
        if self.path is not None:
            _require_text(self.path, "git provenance path")
        _require_digest(self.content_digest, "git provenance contentDigest")


PackProvenance: TypeAlias = LocalPackProvenance | GitPackProvenance


@dataclass(frozen=True, slots=True)
class ResourceBundleManifest:
    version: Literal["dryv.resource-bundle/v1alpha1"]
    kind: Literal["pack"]
    request_id: str
    pack: str
    content_digest: str
    files: tuple[ResourceBundleFile, ...]
    provenance: PackProvenance

    def __post_init__(self) -> None:
        if self.version != RESOURCE_BUNDLE_VERSION:
            raise ValueError(f"unsupported resource bundle version: {self.version!r}")
        if self.kind != "pack":
            raise ValueError("resource bundle kind must be 'pack'")
        _require_text(self.request_id, "resource bundle requestId")
        _require_text(self.pack, "resource bundle pack")
        _require_digest(self.content_digest, "resource bundle contentDigest")
        if not self.files:
            raise ValueError("resource bundle files must not be empty")
        paths = tuple(item.path for item in self.files)
        archives = tuple(item.archive_path for item in self.files)
        if len(set(paths)) != len(paths):
            raise ValueError("resource bundle file paths must be unique")
        if len(set(archives)) != len(archives):
            raise ValueError("resource bundle archive paths must be unique")
        if self.provenance.content_digest != self.content_digest:
            raise ValueError("resource provenance contentDigest must match bundle contentDigest")


@dataclass(frozen=True, slots=True)
class TextBundledResourceFile:
    kind: Literal["text"]
    path: str
    content: str
    sha256: str
    size: int

    def __post_init__(self) -> None:
        _require_resource_path(self.path, "text resource path")
        _require_digest(self.sha256, "text resource sha256")
        if self.size < 0 or len(self.content.encode("utf-8")) != self.size:
            raise ValueError("text resource size must match UTF-8 content")


@dataclass(frozen=True, slots=True)
class BinaryBundledResourceFile:
    kind: Literal["binary"]
    path: str
    content: bytes
    sha256: str
    size: int

    def __post_init__(self) -> None:
        _require_resource_path(self.path, "binary resource path")
        _require_digest(self.sha256, "binary resource sha256")
        if self.size < 0 or len(self.content) != self.size:
            raise ValueError("binary resource size must match content")


BundledResourceFile: TypeAlias = TextBundledResourceFile | BinaryBundledResourceFile


@dataclass(frozen=True, slots=True)
class DecodedPackResourceBundle:
    manifest: ResourceBundleManifest
    files: tuple[BundledResourceFile, ...]

    def __post_init__(self) -> None:
        if tuple(file.path for file in self.files) != tuple(
            item.path for item in self.manifest.files
        ):
            raise ValueError("decoded resource files must match manifest order")
