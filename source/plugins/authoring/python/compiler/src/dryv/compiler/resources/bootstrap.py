"""Project-Python bootstrap used by the reusable Dryv Python compiler.

This file intentionally depends only on the Python standard library and the
project-installed ``dryv.author`` package. It is executed by the project's
Python interpreter, not imported as compiler runtime code.
"""

from __future__ import annotations

import contextlib
import json
import runpy
import sys
from pathlib import Path

from dryv.author import AUTHOR_REPRESENTATION_VERSION
from dryv.author import __version__ as author_version
from dryv.author.app import App, Project
from dryv.author.modules.snapshot.encode import encode_snapshot
from dryv.author.modules.snapshot.entrypoint import author_exports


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
        sys.stderr.write(f"{type(exc).__name__}: {exc}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
