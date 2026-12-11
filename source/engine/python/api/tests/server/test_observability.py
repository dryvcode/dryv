from __future__ import annotations

import asyncio
import logging

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from dryv.engine.runtime import create_engine

from dryv.api.server import create_app
from dryv.api.server.observability import (
    configure_logging,
    log,
    log_routes,
    request_logging_middleware,
    route_descriptions,
)


def test_route_descriptions_cover_public_api_surface() -> None:
    descriptions = route_descriptions(create_app(create_engine()))

    assert descriptions == (
        ("GET", "/", "HTTP"),
        ("GET", "/v1/context/catalog", "HTTP"),
        ("GET", "/v1/context/path", "HTTP"),
        ("POST", "/v1/developer/pack/validate", "HTTP"),
        ("POST", "/v1/developer/pack/test", "HTTP"),
        ("POST", "/v1/developer/author/validate", "HTTP"),
        ("POST", "/v1/developer/author/test/{session_id}/{build_id}", "HTTP"),
        ("POST", "/v1/workspace/inventory", "HTTP"),
        ("POST", "/v1/workspace/blobs", "HTTP"),
        ("POST", "/v1/prepare", "HTTP"),
        ("POST", "/v1/validate", "HTTP"),
        ("POST", "/v1/builds/{session_id}/{build_id}/validate", "HTTP"),
        ("POST", "/v1/plan", "HTTP"),
        ("POST", "/v1/builds/{session_id}/{build_id}/plan", "HTTP"),
        ("GET", "/health", "HTTP"),
        ("POST", "/v1/migrations/plan", "HTTP"),
        ("POST", "/v1/migrations/render", "HTTP"),
        ("POST", "/v1/migrations/verify", "HTTP"),
        ("POST", "/v1/checkpoints/compare", "HTTP"),
        ("GET", "/v1/builds/{session_id}/{build_id}/ir.yaml", "HTTP"),
        ("GET", "/v1/builds/{session_id}/{build_id}/ir.json", "HTTP"),
        ("GET", "/v1/builds/{session_id}/{build_id}/ir.jsonl", "HTTP"),
        ("GET", "/v1/builds/{session_id}/{build_id}/ir.zip", "HTTP"),
        ("WS", "/v1/session", "WebSocket"),
        ("WS", "/v1/authoring/{session_id}/{build_id}", "WebSocket"),
        ("DELETE", "/v1/authoring/{session_id}/{build_id}", "HTTP"),
        ("WS", "/v1/generate", "WebSocket"),
        ("WS", "/v1/builds/{session_id}/{build_id}/generate", "WebSocket"),
    )


def test_route_table_is_grouped_under_one_primary_event(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging(debug=False, color=False)

    log_routes(create_app(create_engine()))

    captured = capsys.readouterr().err
    assert captured.count("Mapped {") == 28
    assert "LOG   [RouterExplorer] Mapped {/, GET} route +0ms" in captured
    assert "Mapped {/v1/developer/pack/validate, POST} route +0ms" in captured
    assert "Mapped {/v1/developer/author/test/{session_id}/{build_id}, POST} route +0ms" in captured
    assert "Mapped {/v1/prepare, POST} route +0ms" in captured
    assert "Mapped {/v1/workspace/inventory, POST} route +0ms" in captured
    assert "Mapped {/v1/builds/{session_id}/{build_id}/ir.yaml, GET} route +0ms" in captured
    assert "Mapped {/v1/session, WS} websocket +0ms" in captured
    assert "Mapped {/v1/builds/{session_id}/{build_id}/generate, WS} websocket +0ms" in captured


def test_normal_debug_log_does_not_create_false_exception_traceback(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging(debug=True, color=False)

    log(logging.INFO, "Bootstrap", "Starting Dryv API")

    captured = capsys.readouterr()
    assert "Starting Dryv API" in captured.err
    assert "--- Logging error ---" not in captured.err
    assert "TypeError" not in captured.err


def test_debug_exception_log_includes_real_traceback(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging(debug=True, color=False)

    try:
        raise RuntimeError("renderer exploded")
    except RuntimeError:
        log(logging.ERROR, "Renderer", "Renderer failed", exc_info=True)

    captured = capsys.readouterr()
    assert "Renderer failed" in captured.err
    assert "RuntimeError: renderer exploded" in captured.err
    assert "--- Logging error ---" not in captured.err


def test_color_mode_emphasizes_primary_message_and_dims_metadata(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging(debug=False, color=True)

    log(
        logging.INFO,
        "Authoring",
        "Canonical Runtime IR accepted",
        details=(("session", "session-95418e40-b4cd-41d7-b858-8b67c43d3208"),),
    )

    captured = capsys.readouterr().err
    assert "\x1b[1mCanonical Runtime IR accepted\x1b[0m" in captured
    assert "\x1b[2m" in captured
    assert "session-95418e40" in captured


def test_structured_metadata_is_flat_and_compact(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging(debug=False, color=False)
    session_id = "session-95418e40-b4cd-41d7-b858-8b67c43d3208"
    build_id = "build-0930e311-4e94-4a0e-9d35-8c8781e6962e"

    log(
        logging.INFO,
        "Authoring",
        "Canonical Runtime IR accepted",
        details=(
            ("session", session_id),
            ("build", build_id),
            ("records", 42),
            ("digest", "sha256:0123456789abcdef0123456789abcdef"),
        ),
    )

    captured = capsys.readouterr().err
    assert "Canonical Runtime IR accepted" in captured
    assert "│" not in captured
    assert "├─" not in captured
    assert "session-95418e40" in captured
    assert "build-0930e311" in captured
    assert "digest sha256:0123456789ab…" in captured
    assert captured.count("LOG   [Authoring]") == 5
    assert session_id not in captured
    assert build_id not in captured


def test_request_logging_reports_status_and_error_detail(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging(debug=False, color=False)

    async def scenario() -> None:
        app = web.Application(middlewares=[request_logging_middleware])

        async def failed(request: web.Request) -> web.Response:
            del request
            return web.json_response(
                {"error": {"code": "demo.failed", "message": "demonstration failure"}},
                status=500,
            )

        app.router.add_get("/failed", failed)
        server = TestServer(app)
        client = TestClient(server)
        await client.start_server()
        try:
            response = await client.get("/failed")
            assert response.status == 500
        finally:
            await client.close()

    asyncio.run(scenario())

    captured = capsys.readouterr().err
    assert "LOG   [HttpLoggerMiddleware]" in captured
    assert "GET /failed" in captured
    assert "--> ✖ 500 ·" in captured
    assert "│" not in captured
    assert "error demo.failed: demonstration failure" in captured
    assert "demo.failed: demonstration failure" in captured


def test_request_logging_uses_route_template_and_compact_identity_metadata(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging(debug=False, color=False)
    session_id = "session-f307139e-ff42-41ba-850c-45d272c3ade6"
    build_id = "build-b4d6b26a-6293-4aa2-8061-042c8a29ba2b"

    async def scenario() -> None:
        app = web.Application(middlewares=[request_logging_middleware])

        async def completed(request: web.Request) -> web.Response:
            del request
            return web.Response(status=204)

        app.router.add_delete("/v1/authoring/{session_id}/{build_id}", completed)
        server = TestServer(app)
        client = TestClient(server)
        await client.start_server()
        try:
            response = await client.delete(f"/v1/authoring/{session_id}/{build_id}")
            assert response.status == 204
        finally:
            await client.close()

    asyncio.run(scenario())

    captured = capsys.readouterr().err
    assert "DELETE /v1/authoring/{session_id}/{build_id}" in captured
    assert "--> ✓ 204 ·" in captured
    assert "session-f307139e" in captured
    assert "build-b4d6b26a" in captured
    assert session_id not in captured
    assert build_id not in captured


def test_context_discovery_routes_serve_engine_results() -> None:
    import asyncio
    import json

    from aiohttp.test_utils import TestClient, TestServer

    async def run() -> None:
        client = TestClient(TestServer(create_app(create_engine())))
        await client.start_server()
        try:
            catalog = await client.get("/v1/context/catalog")
            assert catalog.status == 200
            assert json.loads(await catalog.text())["version"] == "dryv.context/v1alpha1"
            path = "schema.fields[].value.is.boolean"
            ok = await client.get("/v1/context/path", params={"path": path})
            assert ok.status == 200
            assert json.loads(await ok.text())["info"]["field"]["name"] == "boolean"
            bad = await client.get("/v1/context/path", params={"path": "schema.fields[].bogus"})
            assert bad.status == 200
            assert json.loads(await bad.text())["error"]["code"] == "context.path.field_unknown"
        finally:
            await client.close()

    asyncio.run(run())
