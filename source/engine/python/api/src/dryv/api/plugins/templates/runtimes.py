"""Find what can start a template server on this machine.

No version is required up front: a runtime is good enough when the server it starts answers `info`.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from dryv.api.contracts.plugins.templates import RuntimeKind, ServerDescriptor

# Set to the path of one runtime to use it instead of searching, for a client whose PATH the Engine
# does not share (a background service does not see what a shell adds for a version manager).
RUNTIME_OVERRIDES = {
    RuntimeKind.JAVASCRIPT: "DRYV_JAVASCRIPT_RUNTIME",
    RuntimeKind.PYTHON: "DRYV_PYTHON_RUNTIME",
}

_NAMES = {
    RuntimeKind.JAVASCRIPT: ("node", "bun", "deno"),
    RuntimeKind.PYTHON: ("python3", "python"),
}


class RuntimeNotFoundError(RuntimeError):
    pass


def _on_path(name: str) -> str | None:
    """Look only in absolute PATH entries, so a project folder can never supply the runtime."""
    entries = os.environ.get("PATH", "").split(os.pathsep)
    search = os.pathsep.join(entry for entry in entries if Path(entry).is_absolute())
    found = shutil.which(name, path=search) if search else None
    # Windows also looks in the current folder; that result is relative and is not accepted.
    return found if found and Path(found).is_absolute() else None


def _runtimes(kind: RuntimeKind) -> list[str]:
    override = os.environ.get(RUNTIME_OVERRIDES[kind], "").strip()
    if override:
        return [override]
    found = [path for name in _NAMES[kind] if (path := _on_path(name))]
    # The Engine's own interpreter comes first: it is what an installed product ships.
    return [sys.executable, *found] if kind is RuntimeKind.PYTHON else found


def server_commands(descriptor: ServerDescriptor) -> list[tuple[str, ...]]:
    """The commands to try, in order, to start this server over standard input and output."""
    if descriptor.command is not None:
        return [descriptor.command]
    if descriptor.runtime is None:
        raise ValueError(f"template server {descriptor.name!r} is reached by url, not started")
    runtimes = _runtimes(descriptor.runtime)
    if not runtimes:
        names = ", ".join(_NAMES[descriptor.runtime])
        raise RuntimeNotFoundError(
            f"the {descriptor.name} renderer needs a {descriptor.runtime.value} runtime; none of "
            f"{names} is on PATH. Install one or set {RUNTIME_OVERRIDES[descriptor.runtime]}."
        )
    if descriptor.runtime is RuntimeKind.PYTHON:
        assert descriptor.module is not None
        return [(runtime, "-m", descriptor.module) for runtime in runtimes]
    assert descriptor.entry is not None
    return [
        (runtime, "run", "--allow-read", "--allow-env", descriptor.entry)
        if Path(runtime).stem == "deno"
        else (runtime, descriptor.entry)
        for runtime in runtimes
    ]
