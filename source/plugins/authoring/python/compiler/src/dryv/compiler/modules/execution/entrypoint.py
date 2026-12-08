from __future__ import annotations

import runpy
import sys
from dataclasses import dataclass
from pathlib import Path

from dryv.author.app import App, Project
from dryv.author.modules.snapshot.entrypoint import author_exports


class AuthorEntrypointError(RuntimeError):
    """Raised when a Python authoring entrypoint cannot yield one declaration graph."""


@dataclass(frozen=True, slots=True)
class LoadedAuthor:
    author: App | Project
    entrypoint: str
    exported_names: tuple[str, ...]


def load_author_entrypoint(entrypoint: str) -> LoadedAuthor:
    path = Path(entrypoint).expanduser().resolve()
    if not path.is_file():
        raise AuthorEntrypointError(f"authoring entrypoint does not exist: {path}")
    if path.suffix.lower() != ".py":
        raise AuthorEntrypointError("Python authoring entrypoint must use the .py extension")

    entry_root = str(path.parent)
    added_to_path = entry_root not in sys.path
    if added_to_path:
        sys.path.insert(0, entry_root)
    try:
        namespace = runpy.run_path(str(path), run_name="__dryv_authoring__")
    finally:
        if added_to_path:
            sys.path.remove(entry_root)
    found = author_exports(namespace)
    if len(found) > 1 and all(isinstance(value.author, Project) for value in found):
        raise RuntimeError("authoring entrypoint exposes multiple project roots")

    if not found:
        raise AuthorEntrypointError(
            "authoring entrypoint did not expose a dryv.author.App instance; "
            "assign the result of dryv(...) to a module-level name"
        )
    if len(found) > 1:
        exports = sorted(name for value in found for name in value.names)
        raise AuthorEntrypointError(
            "authoring entrypoint exposed multiple independent App graphs: " + ", ".join(exports)
        )

    selected = found[0]
    return LoadedAuthor(author=selected.author, entrypoint=str(path), exported_names=selected.names)
