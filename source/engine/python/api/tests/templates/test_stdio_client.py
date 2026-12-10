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


def _descriptor(tmp_path: Path, source: str = _SERVER) -> ServerDescriptor:
    script = tmp_path / "server.py"
    script.write_text(source)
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
        try:
            assert client.info.name == "fake"
            assert client.info.capabilities == ("analysis.v1alpha1",)
            with pytest.raises(TemplateServerRequestError, match="boom"):
                await client._request("analysis", "{}")
            with pytest.raises(TemplateServerRequestError, match="exited"):
                await client._request("render", "{}")
            with pytest.raises(TemplateServerRequestError):
                await client._request("analysis", "{}")
        finally:
            await client.close()

    asyncio.run(run())


def test_transport_defaults_to_http(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DRYV_TEMPLATE_TRANSPORT", raising=False)
    assert requested_transport() == "http"
    monkeypatch.setenv("DRYV_TEMPLATE_TRANSPORT", "STDIO")
    assert requested_transport() == "stdio"
    monkeypatch.setenv("DRYV_TEMPLATE_TRANSPORT", "carrier-pigeon")
    assert requested_transport() == "http"


@pytest.mark.parametrize(
    "header, ending", [("RES 1 ok", "X"), ("RES 1 huh", "\n"), ("RES 1 ok -1", "\n")]
)
def test_rejects_malformed_response_frames(tmp_path: Path, header: str, ending: str) -> None:
    body = '{"name":"fake","version":"1","protocolVersion":"p","ready":true,"capabilities":[]}'
    frame = (
        f"{header} {len(body)}\n{body}{ending}" if not header.endswith("-1") else "RES 1 ok -1\n\n"
    )
    script = f"import sys\nsys.stdin.buffer.readline()\nsys.stdout.buffer.write({frame.encode()!r})\nsys.stdout.buffer.flush()\n"

    async def run() -> None:
        client: StdioTemplateServerClient | None = None
        try:
            with pytest.raises(TemplateServerRequestError):
                client = await StdioTemplateServerClient.connect(
                    _descriptor(tmp_path, script), cwd=tmp_path
                )
        finally:
            if client is not None:
                await client.close()

    asyncio.run(run())


def test_write_failure_removes_the_pending_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail_write(writer: asyncio.StreamWriter, data: bytes) -> None:
        raise BrokenPipeError("scripted write failure")

    async def run() -> None:
        client = await StdioTemplateServerClient.connect(_descriptor(tmp_path), cwd=tmp_path)
        try:
            with monkeypatch.context() as patch:
                patch.setattr(asyncio.StreamWriter, "write", fail_write)
                with pytest.raises(BrokenPipeError, match="scripted write failure"):
                    await client._request("analysis", "{}")
            assert not client._pending
        finally:
            await client.close()

    asyncio.run(run())
