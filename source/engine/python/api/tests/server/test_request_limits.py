from __future__ import annotations

import asyncio

from aiohttp.test_utils import TestClient, TestServer
from dryv.engine.runtime import create_engine

from dryv.api.server import create_app

_MIB = 1024 * 1024


def test_default_request_limit_accepts_payload_above_aiohttp_default() -> None:
    async def scenario() -> None:
        client = TestClient(TestServer(create_app(create_engine())))
        await client.start_server()
        try:
            response = await client.post(
                "/v1/validate",
                json={"padding": "x" * (2 * _MIB)},
            )
            assert response.status == 400
        finally:
            await client.close()

    asyncio.run(scenario())


def test_request_limit_can_be_lowered_explicitly() -> None:
    async def scenario() -> None:
        client = TestClient(TestServer(create_app(create_engine(), client_max_size=_MIB)))
        await client.start_server()
        try:
            response = await client.post(
                "/v1/validate",
                json={"padding": "x" * (2 * _MIB)},
            )
            assert response.status == 413
        finally:
            await client.close()

    asyncio.run(scenario())
