from __future__ import annotations

import asyncio
import json

from aiohttp.test_utils import TestClient, TestServer
from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    RendererProvider,
    TemplateAnalysisRequest,
    TemplateAnalysisResult,
)
from dryv.engine.modules.generation.rendering import RendererRequest, RendererResponse
from dryv.engine.runtime import create_engine

from dryv.api.contracts.api import API_PROTOCOL_VERSION
from dryv.api.server import create_app


class _Renderer:
    async def provider(self, renderer: str) -> RendererProvider:
        return RendererProvider(name=renderer, version="acceptance-test")

    async def analyze(self, request: TemplateAnalysisRequest) -> TemplateAnalysisResult:
        return TemplateAnalysisResult(
            identity=request.snapshot.identity, requirements=ContextRequirementSet()
        )

    def __init__(self) -> None:
        self.requests: list[RendererRequest] = []

    async def render(self, request: RendererRequest) -> RendererResponse:
        self.requests.append(request)
        return RendererResponse(
            request_id=request.request_id,
            identity=request.identity,
            content="unexpected render",
        )


def _project() -> dict[str, object]:
    return {
        "entrypoint": "dryv.yaml",
        "workspace": {
            "files": [
                {
                    "kind": "text",
                    "path": "dryv.yaml",
                    "content": (
                        "version: dryv/v1alpha1\n"
                        "sources:\n"
                        "  authoring:\n"
                        "    ir: { type: ir, path: dryv.ir.yaml }\n"
                        "  packs:\n"
                        "    local: { path: packs }\n"
                        "destinations:\n"
                        "  output: { path: . }\n"
                        "authoring:\n"
                        "  source: { $ref: '#/sources/authoring/ir' }\n"
                        "packs:\n"
                        "  demo:\n"
                        "    source: { $ref: '#/sources/packs/local', path: demo }\n"
                        "    destination: { $ref: '#/destinations/output' }\n"
                    ),
                },
                {
                    "kind": "text",
                    "path": "dryv.ir.yaml",
                    "content": (
                        """version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: '1'
schemas:
  User:
    group:
      $ref: '#/groups/default'
groups:
  default:
    description: Default owning group
"""
                    ),
                },
                {
                    "kind": "text",
                    "path": "packs/demo/dryv.pack.yaml",
                    "content": (
                        "version: dryv.pack/v1alpha1\n"
                        "key: demo\n"
                        "source: templates\n"
                        "info:\n"
                        "  title: Demo pack\n"
                        "  version: '1'\n"
                        "plugins:\n"
                        "  - name: jinja\n"
                        "    extensions: [.j2]\n"
                        "selections:\n"
                        "  schemas:\n"
                        "    subject: schema\n"
                        "    scope: each\n"
                        "templates:\n"
                        "  schema:\n"
                        "    $ref: '#/selections/schemas'\n"
                        "    output:\n"
                        "      symbol: $(subject.name.pascal)\n"
                    ),
                },
                {
                    "kind": "text",
                    "path": "packs/demo/templates/{schema}/$(subject.name.kebab).py.j2",
                    "content": "class {{ schema.name.pascal }}:\n    pass\n",
                },
            ]
        },
    }


def _request(operation: str, request_id: str) -> dict[str, object]:
    return {
        "contract_version": "dryv.engine/v1alpha1",
        "operation": operation,
        "request_id": request_id,
        "project": _project(),
    }


def test_real_api_transport_plans_renders_and_streams_trace_references() -> None:
    renderer = _Renderer()

    async def exercise() -> None:
        client = TestClient(TestServer(create_app(create_engine(renderer))))
        await client.start_server()
        try:
            validate_response = await client.post(
                "/v1/validate",
                json=_request("validate", "validate-system"),
            )
            assert validate_response.status == 200
            validation = await validate_response.json()
            assert validation["valid"] is True

            plan_response = await client.post(
                "/v1/plan",
                json=_request("plan", "plan-system"),
            )
            assert plan_response.status == 200
            plan = await plan_response.json()
            assert plan["success"] is True
            assert plan["diagnostics"] == []
            assert len(plan["artifacts"]) == 1
            artifact = plan["artifacts"][0]
            assert artifact["pack"] == "demo"
            assert artifact["pack_key"] == "demo"
            assert artifact["template"] == "schema"
            assert artifact["path"] == "user.py"
            assert artifact["mode"] == "rendered"
            assert artifact["renderer"] == "jinja"

            socket = await client.ws_connect("/v1/generate")
            await socket.send_str(
                json.dumps(
                    {
                        "type": "generation.start",
                        "api_version": API_PROTOCOL_VERSION,
                        "request": _request("generate", "generate-system"),
                    }
                )
            )

            events: list[dict[str, object]] = []
            async for message in socket:
                if message.type.name != "TEXT":
                    continue
                event = json.loads(message.data)
                assert isinstance(event, dict)
                events.append(event)
                if event.get("type") == "generation.completed":
                    break
            await socket.close()

            assert [event["type"] for event in events] == [
                "generation.started",
                "artifact.started",
                "artifact.chunk",
                "artifact.completed",
                "generation.completed",
            ]
            artifact_event = events[1]
            assert artifact_event["path"] == "user.py"
            assert artifact_event["trace"]
            assert events[2]["content"] == "unexpected render"
            # The trace travels once, as evidence.trace; the top-level trace is null by default.
            assert events[4]["trace"] is None
            evidence = events[4]["evidence"]
            assert isinstance(evidence, dict)
            completion_trace = evidence["trace"]
            assert isinstance(completion_trace, dict)
            assert completion_trace["version"] == "dryv.trace/v1alpha1"
            assert completion_trace["valuesRedacted"] is True
            assert len(renderer.requests) == 1
        finally:
            await client.close()

    asyncio.run(exercise())


def test_path_table_option_reaches_the_websocket_encoder() -> None:
    async def exercise() -> None:
        client = TestClient(TestServer(create_app(create_engine(_Renderer()))))
        await client.start_server()
        try:
            socket = await client.ws_connect("/v1/generate")
            await socket.send_str(
                json.dumps(
                    {
                        "type": "generation.start",
                        "api_version": API_PROTOCOL_VERSION,
                        "request": _request("generate", "generate-path-table"),
                        "options": {"path_table": True},
                    }
                )
            )
            completed: dict[str, object] = {}
            async for message in socket:
                if message.type.name != "TEXT":
                    continue
                event = json.loads(message.data)
                if event.get("type") == "generation.completed":
                    completed = event
                    break
            await socket.close()
            evidence = completed["evidence"]
            assert isinstance(evidence, dict)
            trace = evidence["trace"]
            assert isinstance(trace, dict)
            paths = trace["paths"]
            assert isinstance(paths, list)
            artifacts = trace["artifacts"]
            assert isinstance(artifacts, list)
            for artifact in artifacts:
                for key in ("requestedPaths", "materializedPaths", "unmaterializedPaths"):
                    assert all(isinstance(index, int) for index in artifact[key])
                    assert all(0 <= index < len(paths) for index in artifact[key])
        finally:
            await client.close()

    asyncio.run(exercise())
