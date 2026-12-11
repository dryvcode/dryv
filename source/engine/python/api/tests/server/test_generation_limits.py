from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest
from aiohttp import WSMsgType
from aiohttp.client_ws import ClientWebSocketResponse
from aiohttp.test_utils import TestClient, TestServer
from dryv.engine.contracts.engine import EngineProject, GenerateRequest, TextFile, VirtualWorkspace
from dryv.engine.runtime import create_engine

from dryv.api.contracts.api import (
    API_PROTOCOL_VERSION,
    GenerationCompleted,
    GenerationStart,
    GenerationStarted,
)
from dryv.api.server import create_app
from dryv.api.server.limits import GenerationLimits
from dryv.api.server.operations import GenerateOperation

_REQUEST = GenerateRequest(
    request_id="limited-generation",
    project=EngineProject(
        workspace=VirtualWorkspace(
            files=[TextFile(path="dryv.yaml", content="version: dryv/v1alpha1\n")]
        )
    ),
)


async def _start_generation(socket: ClientWebSocketResponse) -> None:
    await socket.send_json(
        {
            "type": "generation.start",
            "api_version": API_PROTOCOL_VERSION,
            "request": _REQUEST.model_dump(mode="json"),
        }
    )


def test_engine_api_needs_no_key() -> None:
    async def scenario() -> None:
        client = TestClient(TestServer(create_app(create_engine())))
        await client.start_server()
        try:
            discovery = await client.get("/")
            assert discovery.status == 200
            socket = await client.ws_connect("/v1/generate")
            await _start_generation(socket)
            first = await socket.receive_json(timeout=5)
            assert first["type"] == "generation.started"
            await socket.close()
        finally:
            await client.close()

    asyncio.run(scenario())


def test_generation_timeout_emits_failure_and_releases_slot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async def slow_events(
            _operation: GenerateOperation,
            start: GenerationStart,
        ) -> AsyncIterator[object]:
            yield GenerationStarted(start.request.request_id)
            await asyncio.sleep(1.2)

        monkeypatch.setattr(GenerateOperation, "events", slow_events)
        limits = GenerationLimits(concurrent_generations=1, generation_timeout_seconds=1)
        client = TestClient(TestServer(create_app(create_engine(), generation_limits=limits)))
        await client.start_server()
        try:
            for _ in range(2):
                socket = await client.ws_connect("/v1/generate")
                await _start_generation(socket)
                assert (await socket.receive_json(timeout=1))["type"] == "generation.started"
                failed = await socket.receive_json(timeout=2)
                assert failed["type"] == "generation.failed"
                assert failed["message"] == "generation timed out"
                await socket.receive(timeout=1)
                assert socket.closed
        finally:
            await client.close()

    asyncio.run(scenario())


def test_concurrency_limit_rejects_second_generation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        started = asyncio.Event()
        finish = asyncio.Event()

        async def held_events(
            _operation: GenerateOperation,
            start: GenerationStart,
        ) -> AsyncIterator[object]:
            yield GenerationStarted(start.request.request_id)
            started.set()
            await finish.wait()
            yield GenerationCompleted(start.request.request_id)

        monkeypatch.setattr(GenerateOperation, "events", held_events)
        limits = GenerationLimits(concurrent_generations=1)
        client = TestClient(TestServer(create_app(create_engine(), generation_limits=limits)))
        await client.start_server()
        try:
            first = await client.ws_connect("/v1/generate")
            await _start_generation(first)
            assert (await first.receive_json(timeout=1))["type"] == "generation.started"
            await asyncio.wait_for(started.wait(), timeout=1)

            second = await client.ws_connect("/v1/generate")
            await _start_generation(second)
            rejected = await second.receive_json(timeout=1)
            assert rejected["type"] == "generation.failed"
            assert rejected["message"] == "concurrent generation limit exceeded"
            await second.receive(timeout=1)
            assert second.closed

            finish.set()
            completed = await first.receive_json(timeout=1)
            assert completed["type"] == "generation.completed"
            await first.close()
        finally:
            finish.set()
            await client.close()

    asyncio.run(scenario())


def test_a_client_ping_is_answered_while_generation_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Generation only sends, and aiohttp answers pings only while receiving, so a long run used to leave a
    pinging client (the WebSocket default is every 20 s) without a pong until it dropped the connection."""

    async def scenario() -> None:
        finish = asyncio.Event()

        async def held_events(
            _operation: GenerateOperation,
            start: GenerationStart,
        ) -> AsyncIterator[object]:
            yield GenerationStarted(start.request.request_id)
            await finish.wait()
            yield GenerationCompleted(start.request.request_id)

        monkeypatch.setattr(GenerateOperation, "events", held_events)
        client = TestClient(TestServer(create_app(create_engine())))
        await client.start_server()
        try:
            socket = await client.ws_connect("/v1/generate", autoping=False)
            await _start_generation(socket)
            assert (await socket.receive_json(timeout=1))["type"] == "generation.started"
            await socket.ping()
            message = await socket.receive(timeout=1)
            assert message.type == WSMsgType.PONG
            finish.set()
            assert (await socket.receive_json(timeout=1))["type"] == "generation.completed"
            await socket.close()
        finally:
            finish.set()
            await client.close()

    asyncio.run(scenario())
