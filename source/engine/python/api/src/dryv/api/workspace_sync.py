"""Content-addressed workspace sync scoped to project/client sessions."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class WorkspaceSyncStore:
    _blobs: dict[str, dict[str, bytes]] = field(default_factory=dict)

    def missing(self, scope: str, digests: list[str]) -> list[str]:
        known = self._blobs.get(scope, {})
        return sorted(digest for digest in set(digests) if digest not in known)

    def put(self, scope: str, digest: str, content: bytes) -> None:
        actual = _digest(content)
        if actual != digest:
            raise ValueError(f"workspace blob digest mismatch: expected {digest}, found {actual}")
        self._blobs.setdefault(scope, {})[digest] = content

    def get_text(self, scope: str, digest: str) -> str:
        try:
            content = self._blobs[scope][digest]
        except KeyError as exc:
            raise ValueError(
                f"workspace content digest is not available in this session: {digest}"
            ) from exc
        try:
            return content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(f"workspace content digest is not UTF-8 text: {digest}") from exc


def _digest(content: bytes) -> str:
    return f"sha256:{hashlib.sha256(content).hexdigest()}"


def workspace_scope(project_session_id: str | None, client_session_id: str | None) -> str:
    project = project_session_id or "anonymous-project"
    client = client_session_id or "anonymous-client"
    return f"{project}\0{client}"


def materialize_workspace_refs(payload: object, store: WorkspaceSyncStore, scope: str) -> object:
    if not isinstance(payload, dict):
        return payload
    request = _copy_dict(payload)
    project = request.get("project")
    if not isinstance(project, dict):
        return request
    workspace = project.get("workspace")
    if not isinstance(workspace, dict):
        return request
    files = workspace.get("files")
    if not isinstance(files, list):
        return request
    workspace["files"] = [_materialize_file(item, store, scope) for item in files]
    return request


def _copy_dict(value: dict[Any, Any]) -> dict[Any, Any]:
    copied = dict(value)
    for key, item in list(copied.items()):
        if isinstance(item, dict):
            copied[key] = _copy_dict(item)
        elif isinstance(item, list):
            copied[key] = [
                _copy_dict(entry) if isinstance(entry, dict) else entry for entry in item
            ]
    return copied


def _materialize_file(value: object, store: WorkspaceSyncStore, scope: str) -> object:
    if not isinstance(value, dict):
        return value
    if value.get("kind") != "text" or "content" in value:
        return value
    digest = value.get("digest")
    if not isinstance(digest, str):
        return value
    materialized = dict(value)
    materialized["content"] = store.get_text(scope, digest)
    materialized.pop("digest", None)
    return materialized
