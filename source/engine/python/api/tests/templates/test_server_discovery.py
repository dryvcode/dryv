from __future__ import annotations

import asyncio

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from dryv.engine.runtime import create_engine

from dryv.api.contracts.api import ApiTemplateServerInfo
from dryv.api.contracts.plugins.templates import ServerKind
from dryv.api.server.transport import create_http_routes


def test_root_discovery_includes_api_and_connected_template_server_urls() -> None:
    template_server = ApiTemplateServerInfo(
        kind=ServerKind.TEMPLATE_SERVER,
        name="jinja",
        version="0.1.0",
        protocol_version="dryv.templates/v1alpha1",
        ready=True,
        url="http://127.0.0.1:8765",
        websocket_url="ws://127.0.0.1:8765/v1/ws",
        session_url="http://127.0.0.1:8765/v1/sessions",
        capabilities=("template.upload", "render.file"),
    )

    async def scenario() -> None:
        app = web.Application()
        app.add_routes(
            create_http_routes(
                create_engine(),
                template_servers=lambda: (template_server,),
            )
        )
        server = TestServer(app)
        client = TestClient(server)
        await client.start_server()
        try:
            response = await client.get("/")
            assert response.status == 200
            payload = await response.json()
        finally:
            await client.close()

        assert payload["url"].startswith("http://127.0.0.1:")
        assert "template_server_discovery" in payload["capabilities"]
        assert payload["template_servers"] == [
            {
                "kind": "TEMPLATE_SERVER",
                "name": "jinja",
                "version": "0.1.0",
                "protocol_version": "dryv.templates/v1alpha1",
                "ready": True,
                "url": "http://127.0.0.1:8765",
                "websocket_url": "ws://127.0.0.1:8765/v1/ws",
                "session_url": "http://127.0.0.1:8765/v1/sessions",
                "capabilities": ["template.upload", "render.file"],
            }
        ]

    asyncio.run(scenario())


def test_root_discovery_uses_the_scheme_a_tls_proxy_forwards() -> None:
    async def scenario() -> None:
        app = web.Application()
        app.add_routes(create_http_routes(create_engine()))
        client = TestClient(TestServer(app))
        await client.start_server()
        try:
            response = await client.get("/", headers={"X-Forwarded-Proto": "https"})
            body = await response.json()
        finally:
            await client.close()
        assert body["url"].startswith("https://")
        assert body["client_session"]["websocket_url"].startswith("wss://")

    asyncio.run(scenario())
