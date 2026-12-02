from __future__ import annotations

from pathlib import Path

from dryv.contracts.engine import EngineProject, LogicalPath, TextFile, VirtualWorkspace

from .errors import WorkspaceResourceNotFoundError, WorkspaceResourceTypeError
from .loader import loads
from .parsing import infer_format
from .types import LoadedDocument


def read_workspace_text(workspace: VirtualWorkspace, path: LogicalPath) -> str:
    for resource in workspace.files:
        if resource.path != path:
            continue
        if not isinstance(resource, TextFile):
            raise WorkspaceResourceTypeError(path, "a text file", resource.kind)
        return resource.content
    raise WorkspaceResourceNotFoundError(path)


def load_workspace_document(
    workspace: VirtualWorkspace,
    path: LogicalPath,
) -> LoadedDocument:
    format = infer_format(Path(path))
    return loads(read_workspace_text(workspace, path), format=format)


def load_project_entrypoint(project: EngineProject) -> LoadedDocument:
    return load_workspace_document(project.workspace, project.entrypoint)
