from __future__ import annotations

from pathlib import Path

from pydantic import ValidationError

from dryv.engine.contracts.authoring import AuthorManifest
from dryv.engine.contracts.engine import LogicalPath, VirtualWorkspace

from .errors import LoaderError
from .parsing import infer_format, parse_text
from .workspace import read_workspace_text


class AuthorManifestValidationError(LoaderError):
    def __init__(self, validation_error: ValidationError) -> None:
        self.validation_error = validation_error
        super().__init__("dryv.author.yaml does not match the typed author manifest contract")


def loads_author_manifest(
    content: str,
    *,
    path: LogicalPath = "dryv.author.yaml",
) -> AuthorManifest:
    format = infer_format(Path(path))
    payload = parse_text(content, format)
    try:
        return AuthorManifest.model_validate(payload)
    except ValidationError as exc:
        raise AuthorManifestValidationError(exc) from exc


def load_workspace_author_manifest(
    workspace: VirtualWorkspace,
    path: LogicalPath = "dryv.author.yaml",
) -> AuthorManifest:
    return loads_author_manifest(read_workspace_text(workspace, path), path=path)
