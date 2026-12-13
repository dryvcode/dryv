"""Project-Python bootstrap used by the reusable Dryv Python compiler.

This file intentionally depends only on the Python standard library and the
project-installed ``dryv.author`` package. It is executed by the project's
Python interpreter, not imported as compiler runtime code.
"""

from __future__ import annotations

import contextlib
import json
import re
import runpy
import sys
import sysconfig
import traceback
from pathlib import Path

from dryv.author import AUTHOR_REPRESENTATION_VERSION
from dryv.author import __version__ as author_version
from dryv.author.app import App, Project
from dryv.author.modules.snapshot.encode import encode_snapshot
from dryv.author.modules.snapshot.entrypoint import author_exports

from dryv import author as author_package


def _load_author(entrypoint: Path) -> App | Project:
    entry_root = str(entrypoint.parent)
    if entry_root not in sys.path:
        sys.path.insert(0, entry_root)
    with contextlib.redirect_stdout(sys.stderr):
        namespace = runpy.run_path(str(entrypoint), run_name="__dryv_authoring__")
    found = author_exports(namespace)
    if len(found) > 1 and all(isinstance(value.author, Project) for value in found):
        raise RuntimeError("authoring entrypoint exposes multiple project roots")
    if not found:
        raise RuntimeError(
            "authoring entrypoint did not expose a dryv.author app (dryv.app(...)); "
            "assign the result of dryv(...) to a module-level name"
        )
    if len(found) > 1:
        raise RuntimeError("authoring entrypoint exposed multiple independent Dryv apps")
    return found[0].author


# Marks the one stderr line that carries a located authoring failure to the compiler.
_ERROR_MARKER = "DRYV_AUTHORING_ERROR "


def _is_author_file(filename: str) -> bool:
    if filename.startswith("<"):
        return False
    path = Path(filename).resolve()
    if path == Path(__file__).resolve():
        return False
    libraries = [Path(sysconfig.get_path(name)) for name in ("stdlib", "purelib", "platlib")]
    libraries.extend(Path(item) for item in author_package.__path__)
    return not any(path.is_relative_to(library.resolve()) for library in libraries)


def _location(exc: Exception) -> tuple[str, int] | None:
    """The deepest line the author wrote, or the declaration that failed to capture."""

    if isinstance(exc, SyntaxError) and exc.filename and exc.lineno:
        return exc.filename, exc.lineno
    for frame in reversed(traceback.extract_tb(exc.__traceback__)):
        if frame.lineno is not None and _is_author_file(frame.filename):
            return str(Path(frame.filename).resolve()), frame.lineno
    origin = getattr(exc, "dryv_origin", None)
    if origin is not None and origin.line is not None:
        return origin.path, origin.line
    return None


def _hint(exc: Exception, location: tuple[str, int] | None) -> str:
    """Name the supported call for mistakes Python cannot explain itself."""

    if isinstance(exc, NameError):
        name = getattr(exc, "name", None)
        if isinstance(name, str) and hasattr(author_package.dryv, name):
            return f" (use dryv.{name}, or add: from dryv.author import {name})"
    if location is not None and str(exc) == "'NoneType' object is not callable":
        lines = Path(location[0]).read_text(encoding="utf-8").splitlines()
        source = "\n".join(lines[location[1] - 1 : location[1]])
        if re.search(r"\.(input|output)\s*\(", source):
            return (
                " (input and output are not methods; pass them to the operation: "
                "dryv.Operation(input=InputSchema, output=OutputSchema))"
            )
    return ""


def _report(exc: Exception) -> None:
    location = _location(exc)
    text = exc.msg if isinstance(exc, SyntaxError) else str(exc)
    message = f"{type(exc).__name__}: {text}{_hint(exc, location)}"
    if location is not None:
        message = f"{location[0]}:{location[1]}: {message}"
    report = {
        "message": message,
        "path": None if location is None else location[0],
        "line": None if location is None else location[1],
    }
    sys.stderr.write(f"{_ERROR_MARKER}{json.dumps(report)}\n")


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
            "state": encode_snapshot(author.snapshot()),
        }
        sys.stdout.write(json.dumps(payload, sort_keys=True, separators=(",", ":")))
        sys.stdout.write("\n")
        return 0
    except Exception as exc:
        _report(exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
