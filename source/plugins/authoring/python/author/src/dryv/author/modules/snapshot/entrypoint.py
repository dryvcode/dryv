"""Select exported roots without mistaking registered applications for compilation roots."""

from collections.abc import Mapping
from dataclasses import dataclass

from dryv.author.modules.composition.app import App, _App
from dryv.author.modules.composition.project import Project


@dataclass(frozen=True)
class AuthorExport:
    author: App | Project
    names: tuple[str, ...]


def author_exports(namespace: Mapping[str, object]) -> tuple[AuthorExport, ...]:
    projects = {id(value) for value in namespace.values() if isinstance(value, Project)}
    found: dict[int, tuple[App | Project, list[str]]] = {}
    for name in sorted(namespace):
        value = namespace[name]
        if not isinstance(value, (App, Project)):
            continue
        if projects:
            if id(value) not in projects:
                continue
        elif not isinstance(value, _App) or value._group is not None:
            continue
        identity = id(value)
        if identity in found:
            found[identity][1].append(name)
        else:
            found[identity] = (value, [name])
    return tuple(AuthorExport(author, tuple(names)) for author, names in found.values())
