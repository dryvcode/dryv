from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterable

import aiohttp
import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from dryv.engine.runtime import create_engine

from dryv.api.server import create_app
from dryv.api.server.request_origin import (
    RequestOriginPolicy,
    allowed_hosts_from_env,
    is_loopback_host,
)

Client = TestClient[web.Request, web.Application]
Scenario = Callable[[Client], Awaitable[None]]


def _run(scenario: Scenario, allowed_hosts: Iterable[str] = ()) -> None:
    async def wrapper() -> None:
        client: Client = TestClient(
            TestServer(create_app(create_engine(), allowed_hosts=allowed_hosts))
        )
        await client.start_server()
        try:
            await scenario(client)
        finally:
            await client.close()

    asyncio.run(wrapper())


@pytest.mark.parametrize(
    "host",
    ["localhost", "app.localhost", "127.0.0.1", "127.8.9.1", "::1"],
)
def test_loopback_hosts(host: str) -> None:
    assert is_loopback_host(host)


@pytest.mark.parametrize("host", ["0.0.0.0", "example.com", "localhost.example.com", "10.0.0.1"])
def test_non_loopback_hosts(host: str) -> None:
    assert not is_loopback_host(host)


def test_policy_hosts_and_origins() -> None:
    policy = RequestOriginPolicy(["engine"])
    assert policy.host_allowed("127.0.0.1:8750")
    assert policy.host_allowed("[::1]:8750")
    assert policy.host_allowed("engine:8750")
    assert not policy.host_allowed("rebind.attacker.example:8750")
    assert policy.origin_allowed(None)
    assert policy.origin_allowed("http://localhost:3000")
    assert policy.origin_allowed("vscode-webview://abc123")
    assert policy.origin_allowed("http://tauri.localhost")
    assert not policy.origin_allowed("https://evil.example")
    assert not policy.origin_allowed("null")
    assert not policy.origin_allowed("file://")


def test_allowed_hosts_env() -> None:
    assert allowed_hosts_from_env({"DRYV_API_ALLOWED_HOSTS": "engine, Engine-Gateway"}) == (
        "engine",
        "engine-gateway",
    )
    assert allowed_hosts_from_env({}) == ()


def test_http_serves_loopback_without_origin() -> None:
    async def scenario(client: Client) -> None:
        response = await client.get("/health")
        assert response.status == 200

    _run(scenario)


def test_http_rejects_foreign_host() -> None:
    async def scenario(client: Client) -> None:
        response = await client.get("/health", headers={"Host": "rebind.attacker.example"})
        assert response.status == 421
        assert (await response.json())["error"] == "host_not_allowed"

    _run(scenario)


def test_http_accepts_configured_host() -> None:
    async def scenario(client: Client) -> None:
        response = await client.get("/health", headers={"Host": "engine:8750"})
        assert response.status == 200

    _run(scenario, allowed_hosts=("engine",))


def test_http_rejects_cross_site_origin() -> None:
    async def scenario(client: Client) -> None:
        response = await client.post(
            "/v1/validate", json={}, headers={"Origin": "https://evil.example"}
        )
        assert response.status == 403
        assert (await response.json())["error"] == "origin_not_allowed"

    _run(scenario)


def test_websocket_rejects_cross_site_origin() -> None:
    async def scenario(client: Client) -> None:
        with pytest.raises(aiohttp.WSServerHandshakeError) as refused:
            await client.ws_connect("/v1/generate", headers={"Origin": "https://evil.example"})
        assert refused.value.status == 403

    _run(scenario)


def test_websocket_rejects_foreign_host() -> None:
    async def scenario(client: Client) -> None:
        with pytest.raises(aiohttp.WSServerHandshakeError) as refused:
            await client.ws_connect("/v1/generate", headers={"Host": "rebind.attacker.example"})
        assert refused.value.status == 421

    _run(scenario)


def test_websocket_accepts_local_origin() -> None:
    async def scenario(client: Client) -> None:
        socket = await client.ws_connect(
            "/v1/generate", headers={"Origin": "http://localhost:5173"}
        )
        await socket.close()

    _run(scenario)
