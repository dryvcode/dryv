"""Project-Python bootstrap used by the reusable Dryv Python compiler.

This file intentionally depends only on the Python standard library and the
project-installed ``dryv_author`` package. It is executed by the project's
Python interpreter, not imported as compiler runtime code.
"""

from __future__ import annotations

import contextlib
import json
import runpy
import sys
from dataclasses import fields, is_dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from dryv_author import AUTHOR_REPRESENTATION_VERSION, AppDeclaration, ProjectDeclaration
from dryv_author import __version__ as author_version
from dryv_author.state import DeclarationIdentity


def _type_name(value: object) -> str:
    kind = type(value)
    return f"{kind.__module__}:{kind.__qualname__}"


_IDENTITIES: dict[int, int] = {}


def _encode(value: Any) -> Any:
    if isinstance(value, DeclarationIdentity):
        number = _IDENTITIES.setdefault(id(value), len(_IDENTITIES) + 1)
        return {"$identity": number, "$label": value.label}
    if is_dataclass(value) and not isinstance(value, type):
        return {
            "$type": _type_name(value),
            "$fields": {field.name: _encode(getattr(value, field.name)) for field in fields(value)},
        }
    if isinstance(value, Enum):
        return {"$enum": _type_name(value), "$value": _encode(value.value)}
    if isinstance(value, tuple):
        return {"$tuple": [_encode(item) for item in value]}
    if isinstance(value, list):
        return [_encode(item) for item in value]
    if isinstance(value, dict):
        return {
            "$dict": [
                [_encode(key), _encode(value[key])]
                for key in sorted(value, key=lambda item: str(item))
            ]
        }
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(
        f"unsupported author snapshot value {type(value).__module__}.{type(value).__qualname__}"
    )


def _load_author(entrypoint: Path) -> AppDeclaration | ProjectDeclaration:
    entry_root = str(entrypoint.parent)
    if entry_root not in sys.path:
        sys.path.insert(0, entry_root)
    with contextlib.redirect_stdout(sys.stderr):
        namespace = runpy.run_path(str(entrypoint), run_name="__dryv_authoring__")
    projects = {
        id(value): value for value in namespace.values() if isinstance(value, ProjectDeclaration)
    }
    if len(projects) > 1:
        raise RuntimeError("authoring entrypoint exposes multiple project roots")
    found: dict[int, AppDeclaration | ProjectDeclaration] = {}
    for name in sorted(namespace):
        value = namespace[name]
        if isinstance(value, (AppDeclaration, ProjectDeclaration)) and (
            not projects or id(value) in projects
        ):
            found[id(value)] = value
    if not found:
        raise RuntimeError(
            "authoring entrypoint did not expose a dryv_author app (dryv.app(...)); "
            "assign the result of dryv(...) to a module-level name"
        )
    if len(found) > 1:
        raise RuntimeError("authoring entrypoint exposed multiple independent Dryv apps")
    return next(iter(found.values()))


def main() -> int:
    if len(sys.argv) != 2:
        sys.stderr.write("usage: bootstrap.py <authoring-entrypoint>\n")
        return 2
    entrypoint = Path(sys.argv[1]).expanduser().resolve()
    if not entrypoint.is_file():
        sys.stderr.write(f"authoring entrypoint does not exist: {entrypoint}\n")
        return 2
    try:
        author = _load_author(entrypoint)
        payload = {
            "authorVersion": author_version,
            "authorRepresentation": AUTHOR_REPRESENTATION_VERSION,
            "state": _encode(author.snapshot()),
        }
        sys.stdout.write(json.dumps(payload, sort_keys=True, separators=(",", ":")))
        sys.stdout.write("\n")
        return 0
    except Exception as exc:
        sys.stderr.write(f"{type(exc).__name__}: {exc}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
