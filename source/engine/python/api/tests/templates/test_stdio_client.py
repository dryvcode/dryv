"""The stdio Template Server client against a tiny scripted server, including a server that dies."""

from __future__ import annotations

import asyncio
import sys
import textwrap
from pathlib import Path

import pytest

from dryv.api.contracts.plugins.templates import SERVER_API_VERSION, ServerDescriptor, ServerKind
from dryv.api.plugins.templates.client import TemplateServerRequestError
from dryv.api.plugins.templates.stdio_client import StdioTemplateServerClient, requested_transport

_SERVER = textwrap.dedent(
    """
    import json, sys
    inp, out = sys.stdin.buffer, sys.stdout.buffer
    def reply(i, ok, body):
        data = body.encode()
        out.write(f"RES {i} {'ok' if ok else 'err'} {len(data)}\\n".encode() + data + b"\\n"); out.flush()
    while True:
        header = inp.readline()
        if not header:
            break
        _, i, op, size = header.decode().split()
        body = inp.read(int(size) + 1)[:-1].decode()
        if op == "info":
            reply(i, True, json.dumps({"name": "fake", "version": "1", "protocolVersion": "p",
                                       "ready": True, "capabilities": ["analysis.v1alpha1"]}))
        elif op == "analysis":
            reply(i, False, "boom")
        else:
            sys.exit(3)
    """
)


def _descriptor(tmp_path: Path) -> ServerDescriptor:
    script = tmp_path / "server.py"
    script.write_text(_SERVER)
    return ServerDescriptor(
        api_version=SERVER_API_VERSION,
        kind=ServerKind.TEMPLATE_SERVER,
        name="fake",
        url="http://127.0.0.1:1",
        stdio_command=(sys.executable, str(script)),
    )


def test_connects_reports_errors_and_fails_pending_when_the_server_dies(tmp_path: Path) -> None:
    async def run() -> None:
        client = await StdioTemplateServerClient.connect(_descriptor(tmp_path), cwd=tmp_path)
        assert client.info.name == "fake"
        assert client.info.capabilities == ("analysis.v1alpha1",)
        with pytest.raises(TemplateServerRequestError, match="boom"):
            await client._request("analysis", "{}")
        with pytest.raises(TemplateServerRequestError, match="exited"):
            await client._request("render", "{}")
        with pytest.raises(TemplateServerRequestError):
            await client._request("analysis", "{}")
        await client.close()

    asyncio.run(run())


def test_transport_defaults_to_http(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DRYV_TEMPLATE_TRANSPORT", raising=False)
    assert requested_transport() == "http"
    monkeypatch.setenv("DRYV_TEMPLATE_TRANSPORT", "STDIO")
    assert requested_transport() == "stdio"
    monkeypatch.setenv("DRYV_TEMPLATE_TRANSPORT", "carrier-pigeon")
    assert requested_transport() == "http"
