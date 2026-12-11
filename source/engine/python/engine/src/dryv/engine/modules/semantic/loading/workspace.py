from __future__ import annotations

from pathlib import Path

from dryv.engine.contracts.engine import (
    BinaryFile,
    EngineProject,
    LogicalPath,
    TextFile,
    VirtualWorkspace,
)
from dryv.engine.work_counters import RESOURCE_READ, count

from .errors import WorkspaceResourceNotFoundError, WorkspaceResourceTypeError
from .loader import loads
from .parsing import infer_format
from .types import LoadedDocument

_resource_cache: tuple[VirtualWorkspace, int, dict[LogicalPath, TextFile | BinaryFile]] | None = (
    None
)


def _resources_by_path(workspace: VirtualWorkspace) -> dict[LogicalPath, TextFile | BinaryFile]:
    """Path index of one workspace (the first resource for a path wins), kept while that workspace is in use.

    Planning and rendering read many files per request; scanning `workspace.files` for each read made the cost
    grow with files times reads.
    """
    global _resource_cache
    cached = _resource_cache
    if cached is None or cached[0] is not workspace or cached[1] != len(workspace.files):
        index: dict[LogicalPath, TextFile | BinaryFile] = {}
        for resource in workspace.files:
            index.setdefault(resource.path, resource)
        cached = (workspace, len(workspace.files), index)
        _resource_cache = cached
    return cached[2]


def read_workspace_text(workspace: VirtualWorkspace, path: LogicalPath) -> str:
    count(RESOURCE_READ)
    resource = _resources_by_path(workspace).get(path)
    if resource is None:
        raise WorkspaceResourceNotFoundError(path)
    if not isinstance(resource, TextFile):
        raise WorkspaceResourceTypeError(path, "a text file", resource.kind)
    return resource.content


def load_workspace_document(
    workspace: VirtualWorkspace,
    path: LogicalPath,
) -> LoadedDocument:
    format = infer_format(Path(path))
    return loads(read_workspace_text(workspace, path), format=format)


def load_project_entrypoint(project: EngineProject) -> LoadedDocument:
    return load_workspace_document(project.workspace, project.entrypoint)
