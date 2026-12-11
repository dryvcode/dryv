"""The renderer adapter over stdio: restart after a crash, remote servers, unknown renderers, request timeout."""

from __future__ import annotations

import asyncio
import sys
import textwrap
from pathlib import Path

import pytest
from dryv.engine.contracts.generation.templates import (
    RendererProvider,
    TemplateAnalysisRequest,
    TemplateResource,
    TemplateSnapshot,
)
from dryv.engine.work_counters import current_counts, work_counted

from dryv.api.contracts.plugins.templates import SERVER_API_VERSION, ServerDescriptor, ServerKind
from dryv.api.engine import TemplateRendererAdapter
from dryv.api.engine.rendering import TemplateRendererConfigurationError, _RendererDescriptor
from dryv.api.plugins.templates.client import TemplateServerRequestError
from dryv.api.plugins.templates.stdio_client import StdioTemplateServerClient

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
                                       "ready": True,
                                       "capabilities": ["analysis.v1alpha1", "render.snapshot.strict"]}))
        elif op == "analysis" and "die" in body:
            sys.exit(3)
        elif op == "analysis" and "hang" in body:
            import time; time.sleep(30)
        elif op == "analysis":
            from dryv.engine.contracts.generation.templates import (
                ContextRequirementSet, TemplateAnalysisRequest, TemplateAnalysisResult)
            request = TemplateAnalysisRequest.model_validate_json(body)
            reply(i, True, TemplateAnalysisResult(
                identity=request.snapshot.identity,
                requirements=ContextRequirementSet()).model_dump_json())
    """
)


def _descriptor(tmp_path: Path, url: str = "http://127.0.0.1:1") -> ServerDescriptor:
    script = tmp_path / "server.py"
    script.write_text(_SERVER)
    return ServerDescriptor(
        api_version=SERVER_API_VERSION,
        kind=ServerKind.TEMPLATE_SERVER,
        name="fake",
        url=url,
        stdio_command=(sys.executable, str(script)),
    )


def _adapter(tmp_path: Path, url: str = "http://127.0.0.1:1") -> TemplateRendererAdapter:
    return TemplateRendererAdapter(
        {
            "fake": _RendererDescriptor(
                source=tmp_path / "dryv.server.yaml", descriptor=_descriptor(tmp_path, url)
            )
        }
    )


def _request(content: str) -> TemplateAnalysisRequest:
    return TemplateAnalysisRequest(
        snapshot=TemplateSnapshot(
            provider=RendererProvider(
                name="fake", version="1", analysis=True, strict=True, hermetic=True
            ),
            root="root.t",
            resources=(TemplateResource.create("root.t", content),),
        )
    )


def test_an_unconfigured_renderer_is_rejected_and_never_reaches_a_url(tmp_path: Path) -> None:
    async def run() -> None:
        adapter = _adapter(tmp_path)
        with pytest.raises(TemplateRendererConfigurationError, match="not configured"):
            await adapter.provider("http://evil.example")

    asyncio.run(run())


def test_a_remote_server_is_never_started_over_stdio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DRYV_TEMPLATE_TRANSPORT", "stdio")
    started: list[object] = []

    async def fake_connect(*args: object, **kwargs: object) -> object:
        started.append(args)
        raise RuntimeError("stdio must not be used for a remote url")

    monkeypatch.setattr(StdioTemplateServerClient, "connect", fake_connect)

    async def run() -> None:
        adapter = _adapter(tmp_path, url="https://templates.example.com")
        # The HTTP path is taken: it fails to reach the remote host, but never starts a local command.
        with pytest.raises(Exception) as raised:
            await asyncio.wait_for(adapter.provider("fake"), timeout=15)
        assert "stdio must not be used" not in str(raised.value)

    asyncio.run(run())
    assert started == []


def test_a_server_that_exits_is_started_again_and_counted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DRYV_TEMPLATE_TRANSPORT", "stdio")

    async def run() -> dict[str, int]:
        adapter = _adapter(tmp_path)
        with work_counted():
            await adapter.analyze(_request("one"))
            with pytest.raises(TemplateServerRequestError):
                await adapter.analyze(_request("die"))
            await asyncio.sleep(0.2)
            await adapter.analyze(_request("two"))  # a new process answers
            await adapter.close()
            return current_counts()

    counts = asyncio.run(run())
    assert counts["renderer.fake.stdio.analysis"] == 3


def test_a_request_that_never_answers_times_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DRYV_TEMPLATE_TRANSPORT", "stdio")
    monkeypatch.setenv("DRYV_TEMPLATE_SERVER_TIMEOUT_SECONDS", "0.5")

    async def run() -> None:
        adapter = _adapter(tmp_path)
        with pytest.raises(TimeoutError):
            await adapter.analyze(_request("hang"))
        await adapter.close()

    asyncio.run(run())
