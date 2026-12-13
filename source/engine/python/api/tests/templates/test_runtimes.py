from __future__ import annotations

import sys
from pathlib import Path

import pytest

from dryv.api.contracts.plugins.templates import (
    SERVER_API_VERSION,
    RuntimeKind,
    ServerDescriptor,
    ServerKind,
)
from dryv.api.plugins.templates.runtimes import RuntimeNotFoundError, server_commands


def _script_server() -> ServerDescriptor:
    return ServerDescriptor(
        api_version=SERVER_API_VERSION,
        kind=ServerKind.TEMPLATE_SERVER,
        name="fake",
        runtime=RuntimeKind.JAVASCRIPT,
        entry="server.js",
    )


def _executable(folder: Path, name: str) -> str:
    folder.mkdir(exist_ok=True)
    path = folder / name
    path.write_text("#!/bin/sh\n")
    path.chmod(0o755)
    return str(path)


@pytest.mark.skipif(sys.platform == "win32", reason="uses shell scripts as runtimes")
def test_runtimes_come_from_absolute_path_entries_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    node = _executable(tmp_path / "bin", "node")
    _executable(tmp_path / "project", "bun")
    monkeypatch.chdir(tmp_path / "project")
    monkeypatch.delenv("DRYV_JAVASCRIPT_RUNTIME", raising=False)
    monkeypatch.setenv("PATH", f".:{tmp_path / 'bin'}")

    assert server_commands(_script_server()) == [(node, "server.js")]


def test_an_override_is_the_only_runtime_tried(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DRYV_JAVASCRIPT_RUNTIME", "/opt/deno")

    [command] = server_commands(_script_server())

    assert command == ("/opt/deno", "run", "--allow-read", "--allow-env", "server.js")


def test_a_missing_runtime_is_named(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DRYV_JAVASCRIPT_RUNTIME", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))

    with pytest.raises(RuntimeNotFoundError, match="needs a javascript runtime"):
        server_commands(_script_server())


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"url": "http://127.0.0.1:1", "command": ("x",)},
        {"runtime": RuntimeKind.PYTHON, "entry": "server.py"},
    ],
)
def test_a_server_declares_exactly_one_way_to_reach_it(fields: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        ServerDescriptor(
            api_version=SERVER_API_VERSION,
            kind=ServerKind.TEMPLATE_SERVER,
            name="fake",
            **fields,  # type: ignore[arg-type]
        )
