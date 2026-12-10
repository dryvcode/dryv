"""The stdio transport answers exactly what the HTTP endpoints answer."""

from __future__ import annotations

import asyncio
import io
import json
import subprocess
import sys

import pytest
from aiohttp.test_utils import TestClient, TestServer
from dryv.engine.contracts.generation.templates import (
    RendererProvider,
    TemplateAnalysisRequest,
    TemplateRenderRequest,
    TemplateResource,
    TemplateSnapshot,
)

from dryv.templating.jinja import __version__
from dryv.templating.jinja.rendering.analysis import analyze_snapshot
from dryv.templating.jinja.server import create_app
from dryv.templating.jinja.server.stdio import handle, serve_stdio


def snapshot(content: str) -> TemplateSnapshot:
    return TemplateSnapshot(
        provider=RendererProvider(name="jinja", version=__version__),
        root="root.j2",
        resources=(TemplateResource.create("root.j2", content),),
    )


def _frame(request_id: int, op: str, body: str) -> bytes:
    data = body.encode("utf-8")
    return f"REQ {request_id} {op} {len(data)}\n".encode("ascii") + data + b"\n"


def _responses(raw: bytes) -> list[tuple[int, str, str]]:
    stream = io.BytesIO(raw)
    answers: list[tuple[int, str, str]] = []
    while header := stream.readline():
        _, request_id, status, size = header.decode("ascii").split()
        body = stream.read(int(size)).decode("utf-8")
        stream.read(1)
        answers.append((int(request_id), status, body))
    return answers


def test_info_reports_the_protocol_and_capabilities() -> None:
    info = json.loads(handle("info", ""))
    assert info["kind"] == "TEMPLATE_SERVER" and info["name"] == "jinja" and info["ready"] is True
    assert "render.snapshot.strict" in info["capabilities"]


def test_analysis_and_render_match_the_http_capability() -> None:
    s = snapshot("class {{ schema.name.pascal }}: {{ file.symbol }}")
    analysis = analyze_snapshot(s)
    request = TemplateAnalysisRequest(snapshot=s)
    assert handle("analysis", request.model_dump_json()) == analysis.model_dump_json()

    render = TemplateRenderRequest.model_validate_json(
        json.dumps(
            {
                "request_id": "r1",
                "snapshot": json.loads(s.model_dump_json()),
                "identity": json.loads(analysis.identity.model_dump_json()),
                "context": {"schema": {"name": {"pascal": "User"}}, "file": {"symbol": "UserDto"}},
            }
        )
    )
    rendered = json.loads(handle("render", render.model_dump_json()))
    assert rendered["content"] == "class User: UserDto"
    assert rendered["request_id"] == "r1"


def test_requests_are_answered_in_order_and_errors_do_not_stop_the_loop() -> None:
    s = snapshot("{{ file.symbol }}")
    good = TemplateAnalysisRequest(snapshot=s).model_dump_json()
    source = io.BytesIO(
        _frame(1, "analysis", good) + _frame(2, "analysis", "{}") + _frame(3, "info", "")
    )
    sink = io.BytesIO()
    serve_stdio(source, sink)
    answers = _responses(sink.getvalue())
    assert [(a[0], a[1]) for a in answers] == [(1, "ok"), (2, "err"), (3, "ok")]


def test_the_process_serves_over_stdin_and_stdout() -> None:
    process = subprocess.run(
        [sys.executable, "-m", "dryv.templating.jinja.cli.serve", "stdio"],
        input=_frame(7, "info", "") + _frame(8, "nope", ""),
        capture_output=True,
        check=True,
        timeout=10,
    )
    answers = _responses(process.stdout)
    assert answers[0][:2] == (7, "ok") and json.loads(answers[0][2])["name"] == "jinja"
    assert answers[1][:2] == (8, "err")


@pytest.mark.parametrize(
    ("template", "expected"),
    [
        ("{{ file.symbol.missing.deeper }}", "UndefinedError"),
        ("{{ 1 // (file.symbol | length - 4) }}", "ZeroDivisionError"),
    ],
)
def test_a_failing_template_reports_why_and_the_server_keeps_serving(
    template: str, expected: str
) -> None:
    s = snapshot(template)
    request = TemplateRenderRequest.model_validate_json(
        json.dumps(
            {
                "request_id": "r1",
                "snapshot": json.loads(s.model_dump_json()),
                "identity": json.loads(analyze_snapshot(s).identity.model_dump_json()),
                "context": {"file": {"symbol": "User"}},
            }
        )
    )
    sink = io.BytesIO()
    serve_stdio(
        io.BytesIO(_frame(1, "render", request.model_dump_json()) + _frame(2, "info", "")), sink
    )
    failed, after = _responses(sink.getvalue())
    assert failed[1] == "err" and expected in failed[2]
    assert after[1] == "ok"

    async def over_http() -> tuple[int, str]:
        async with TestClient(TestServer(create_app())) as client:
            response = await client.post("/render", data=request.model_dump_json())
            return response.status, await response.text()

    status, body = asyncio.run(over_http())
    assert status == 400 and expected in body


@pytest.mark.parametrize("count", ["-1", "0.5", "NaN", "Infinity"])
def test_rejects_invalid_byte_counts(count: str) -> None:
    with pytest.raises(ValueError):
        serve_stdio(io.BytesIO(f"REQ 1 info {count}\n\n".encode()), io.BytesIO())


@pytest.mark.parametrize("ending", [b"X", b""])
def test_rejects_wrong_or_missing_body_terminator(ending: bytes) -> None:
    with pytest.raises(ValueError, match="request body must end with a newline"):
        serve_stdio(io.BytesIO(b"REQ 1 info 0\n" + ending), io.BytesIO())
