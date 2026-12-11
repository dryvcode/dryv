from __future__ import annotations

import asyncio
from pathlib import Path
from typing import cast

import pytest
from dryv.engine.contracts.generation.templates import (
    RendererContext,
    RendererProvider,
    TemplateRenderResult,
    TemplateResource,
    TemplateSnapshot,
)
from dryv.engine.modules.generation.rendering import RendererRequest

from dryv.api.contracts.json import JsonObject
from dryv.api.contracts.plugins.templates import (
    SERVER_API_VERSION,
    ServerDescriptor,
    ServerInfo,
    ServerKind,
)
from dryv.api.engine import TemplateRendererAdapter
from dryv.api.plugins.templates import TemplateServerClient, TemplateSession


class _FakeSession:
    def __init__(self) -> None:
        self.templates: list[tuple[str, str]] = []
        self.rendered: list[tuple[str, str, JsonObject, JsonObject]] = []
        self.closed = False

    async def put_template(self, template_id: str, content: str) -> None:
        self.templates.append((template_id, content))

    async def render_file(
        self,
        file_id: str,
        template_id: str,
        context: JsonObject,
        configuration: JsonObject | None = None,
    ) -> str:
        assert configuration is not None
        self.rendered.append((file_id, template_id, context, configuration))
        return "rendered\n"

    async def close(self) -> None:
        self.closed = True


class _FakeClient:
    def __init__(self, session: _FakeSession) -> None:
        self.descriptor = ServerDescriptor(
            api_version=SERVER_API_VERSION,
            kind=ServerKind.TEMPLATE_SERVER,
            name="jinja",
            url="http://127.0.0.1:8765",
        )
        self.info = ServerInfo(
            kind=ServerKind.TEMPLATE_SERVER,
            name="jinja",
            version="test",
            protocol_version="dryv.templates/v1alpha1",
            ready=True,
            websocket_url="ws://127.0.0.1:8765/v1/ws",
            session_url="http://127.0.0.1:8765/v1/sessions",
            capabilities=("render.snapshot.strict", "analysis.v1alpha1", "render.hermetic"),
        )
        self.session = session
        self.closed = False

    async def open_session(self, client_id: str | None = None) -> TemplateSession:
        del client_id
        return cast(TemplateSession, self.session)

    async def close(self) -> None:
        self.closed = True

    async def render_snapshot(self, request: RendererRequest) -> TemplateRenderResult:
        assert request.context.root == {"name": "User"}
        return TemplateRenderResult(
            request_id=request.request_id, identity=request.identity, content="rendered\n"
        )


def test_renderer_adapter_connects_servers_and_sends_explicit_template_context(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    descriptor = tmp_path / "dryv.server.yaml"
    descriptor.write_text(
        "apiVersion: dryv.server/v1alpha1\n"
        "servers:\n"
        "  - kind: TEMPLATE_SERVER\n"
        "    name: jinja\n"
        "    url: http://127.0.0.1:8765\n",
        encoding="utf-8",
    )
    session = _FakeSession()
    client = _FakeClient(session)

    async def connect(
        cls: type[TemplateServerClient],
        descriptor_path: str | Path,
        *,
        descriptor: ServerDescriptor | None = None,
        http: object | None = None,
    ) -> TemplateServerClient:
        del cls, descriptor_path, descriptor, http
        return cast(TemplateServerClient, client)

    monkeypatch.setattr(TemplateServerClient, "connect", classmethod(connect))
    adapter = TemplateRendererAdapter.from_descriptor_paths([descriptor])

    async def exercise() -> None:
        servers = await adapter.connect_all()
        assert len(servers) == 1
        assert servers[0].name == "jinja"
        assert servers[0].url == "http://127.0.0.1:8765"
        assert servers[0].websocket_url == "ws://127.0.0.1:8765/v1/ws"

        snapshot = TemplateSnapshot(
            provider=RendererProvider(name="jinja", version="test"),
            root="types.j2",
            resources=(TemplateResource.create("types.j2", "class {{ name }}: pass\n"),),
        )
        response = await adapter.render(
            RendererRequest(
                request_id="render-1",
                snapshot=snapshot,
                identity=snapshot.identity,
                context=RendererContext({"name": "User"}),
            )
        )

        assert response.request_id == "render-1"
        assert response.identity == snapshot.identity
        assert response.content == "rendered\n"
        assert session.templates == []
        assert session.rendered == []

        await adapter.close()

    asyncio.run(exercise())


def test_renderer_adapter_connects_custom_renderer_from_registry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = tmp_path / "dryv.server.yaml"
    registry.write_text(
        "apiVersion: dryv.server/v1alpha1\n"
        "servers:\n"
        "  - kind: TEMPLATE_SERVER\n"
        "    name: custom\n"
        "    url: http://127.0.0.1:8799\n",
        encoding="utf-8",
    )
    session = _FakeSession()
    client = _FakeClient(session)
    client.descriptor = ServerDescriptor(
        api_version=SERVER_API_VERSION,
        kind=ServerKind.TEMPLATE_SERVER,
        name="custom",
        url="http://127.0.0.1:8799",
    )
    client.info = ServerInfo(
        kind=ServerKind.TEMPLATE_SERVER,
        name="custom",
        version="test",
        protocol_version="dryv.templates/v1alpha1",
        ready=True,
        websocket_url="ws://127.0.0.1:8799/v1/ws",
        session_url="http://127.0.0.1:8799/v1/sessions",
        capabilities=("render.snapshot.strict", "analysis.v1alpha1", "render.hermetic"),
    )

    seen: list[tuple[Path, ServerDescriptor | None]] = []

    async def connect(
        cls: type[TemplateServerClient],
        descriptor_path: str | Path,
        *,
        descriptor: ServerDescriptor | None = None,
        http: object | None = None,
    ) -> TemplateServerClient:
        del cls, http
        seen.append((Path(descriptor_path), descriptor))
        return cast(TemplateServerClient, client)

    monkeypatch.setattr(TemplateServerClient, "connect", classmethod(connect))
    adapter = TemplateRendererAdapter.from_descriptor_paths([registry])

    async def exercise() -> None:
        servers = await adapter.connect_all()

        assert adapter.renderers == ("custom",)
        assert servers[0].name == "custom"
        assert seen == [
            (
                registry.resolve(),
                ServerDescriptor(
                    api_version=SERVER_API_VERSION,
                    kind=ServerKind.TEMPLATE_SERVER,
                    name="custom",
                    url="http://127.0.0.1:8799",
                ),
            )
        ]
        await adapter.close()

    asyncio.run(exercise())
    assert session.closed is True
    assert client.closed is True


def test_owned_template_client_allows_cold_rendering_without_loosening_connect_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import httpx

    import dryv.api.plugins.templates.client as client_module

    descriptor = ServerDescriptor(
        api_version=SERVER_API_VERSION,
        kind=ServerKind.TEMPLATE_SERVER,
        name="jinja",
        url="http://127.0.0.1:8765",
    )
    timeouts: list[httpx.Timeout] = []

    async def discover(descriptor: ServerDescriptor, *, http: httpx.AsyncClient) -> ServerInfo:
        timeouts.append(http.timeout)
        return ServerInfo(
            kind=ServerKind.TEMPLATE_SERVER,
            name=descriptor.name,
            version="test",
            protocol_version="dryv.templates/v1alpha1",
            ready=True,
            websocket_url="ws://127.0.0.1:8765/ws",
            session_url="http://127.0.0.1:8765/sessions",
            capabilities=(),
        )

    monkeypatch.setattr(client_module, "discover_server", discover)

    async def exercise() -> None:
        client = await TemplateServerClient.connect(tmp_path / "server.yaml", descriptor=descriptor)
        await client.close()
        async with httpx.AsyncClient(timeout=2.0) as injected:
            client = await TemplateServerClient.connect(
                tmp_path / "server.yaml", descriptor=descriptor, http=injected
            )
            await client.close()
            assert not injected.is_closed

    asyncio.run(exercise())
    assert timeouts[0].read == 60.0
    assert timeouts[0].connect == 10.0
    assert timeouts[1].read == 2.0


def test_template_server_request_timeout_is_configurable(monkeypatch: pytest.MonkeyPatch) -> None:
    from dryv.api.plugins.templates.client import REQUEST_TIMEOUT_ENV, request_timeout_seconds

    monkeypatch.delenv(REQUEST_TIMEOUT_ENV, raising=False)
    assert request_timeout_seconds() == 60.0
    monkeypatch.setenv(REQUEST_TIMEOUT_ENV, "180")
    assert request_timeout_seconds() == 180.0
    for bad in ("0", "-3", "soon"):
        monkeypatch.setenv(REQUEST_TIMEOUT_ENV, bad)
        assert request_timeout_seconds() == 60.0
