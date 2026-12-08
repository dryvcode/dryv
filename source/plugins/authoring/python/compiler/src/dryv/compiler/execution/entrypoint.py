from __future__ import annotations

import runpy
import sys
from dataclasses import dataclass
from pathlib import Path

from dryv.author import AppDeclaration, ProjectDeclaration


class AuthorEntrypointError(RuntimeError):
    """Raised when a Python authoring entrypoint cannot yield one declaration graph."""


@dataclass(frozen=True, slots=True)
class LoadedAuthor:
    author: AppDeclaration | ProjectDeclaration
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
        namespace = runpy.run_path(str(path), run_name="__dryv.authoring__")
    finally:
        if added_to_path:
            sys.path.remove(entry_root)
    projects = {
        id(value): value for value in namespace.values() if isinstance(value, ProjectDeclaration)
    }
    if len(projects) > 1:
        raise RuntimeError("authoring entrypoint exposes multiple project roots")
    found: dict[int, tuple[AppDeclaration | ProjectDeclaration, list[str]]] = {}
    for name in sorted(namespace):
        value = namespace[name]
        if not isinstance(value, (AppDeclaration, ProjectDeclaration)) or (
            projects and id(value) not in projects
        ):
            continue
        identity = id(value)
        existing = found.get(identity)
        if existing is None:
            found[identity] = (value, [name])
        else:
            existing[1].append(name)

    if not found:
        raise AuthorEntrypointError(
            "authoring entrypoint did not expose a dryv.author.AppDeclaration instance; "
            "assign the result of dryv(...) to a module-level name"
        )
    if len(found) > 1:
        exports = sorted(name for _, names in found.values() for name in names)
        raise AuthorEntrypointError(
            "authoring entrypoint exposed multiple independent AppDeclaration graphs: "
            + ", ".join(exports)
        )

    author, names = next(iter(found.values()))
    return LoadedAuthor(author=author, entrypoint=str(path), exported_names=tuple(sorted(names)))
