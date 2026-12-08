"""The stdio transport answers exactly what the HTTP endpoints answer."""

from __future__ import annotations

import io
import json
import subprocess
import sys

from dryv.engine.contracts.generation.templates import (
    RendererProvider,
    TemplateAnalysisRequest,
    TemplateRenderRequest,
    TemplateResource,
    TemplateSnapshot,
)

from dryv.templating.jinja import __version__
from dryv.templating.jinja.rendering.analysis import analyze_snapshot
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
    )
    answers = _responses(process.stdout)
    assert answers[0][:2] == (7, "ok") and json.loads(answers[0][2])["name"] == "jinja"
    assert answers[1][:2] == (8, "err")
