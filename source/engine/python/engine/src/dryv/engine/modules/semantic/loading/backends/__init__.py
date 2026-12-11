"""Built-in authoring backends: backend IDs resolve to implementation-owned manifests."""

from __future__ import annotations

from functools import cache
from importlib.resources import files

from dryv.engine.contracts.authoring import AuthorManifest
from dryv.engine.modules.semantic.loading.author import loads_author_manifest

BUILTIN_BACKENDS = ("dryv.python", "dryv.typescript")


@cache
def builtin_author_manifest(backend: str) -> AuthorManifest | None:
    """The manifest bundled for a known backend ID, or None when the ID is unknown.

    Read once per process: the manifest is a frozen contract, and a file-access trace showed this file opened
    ten times in one generation."""

    if backend not in BUILTIN_BACKENDS:
        return None
    resource = files(__package__).joinpath(f"{backend}.yaml")
    return loads_author_manifest(resource.read_text(encoding="utf-8"), path=f"{backend}.yaml")
