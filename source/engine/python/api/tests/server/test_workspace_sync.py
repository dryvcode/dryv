from __future__ import annotations

import asyncio
import hashlib
import json
from typing import cast

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from dryv.engine.runtime import create_engine

from dryv.api.server import create_app


def _digest(content: str) -> str:
    return f"sha256:{hashlib.sha256(content.encode()).hexdigest()}"


async def _post_json(
    client: TestClient[web.Request, web.Application],
    path: str,
    payload: object,
    *,
    project: str = "p1",
    client_id: str = "c1",
) -> dict[str, object]:
    response = await client.post(
        path,
        json=payload,
        headers={"Dryv-Project-Session": project, "Dryv-Client-Session": client_id},
    )
    assert response.status == 200, await response.text()
    return cast(dict[str, object], json.loads(await response.text()))


def _validate_request(content: str) -> dict[str, object]:
    return {
        "contract_version": "dryv.engine/v1alpha1",
        "operation": "validate",
        "request_id": "sync-validate",
        "project": {
            "entrypoint": "dryv.yaml",
            "workspace": {
                "files": [
                    {"kind": "text", "path": "dryv.yaml", "digest": _digest(content)},
                ],
            },
        },
    }


def test_workspace_sync_reuses_blobs_and_materializes_engine_workspace() -> None:
    content = "version: dryv/v1alpha1\nsources: {}\npacks: {}\n"

    async def scenario() -> None:
        client = TestClient(TestServer(create_app(create_engine())))
        await client.start_server()
        try:
            first = await _post_json(
                client, "/v1/workspace/inventory", {"digests": [_digest(content)]}
            )
            assert first["missing"] == [_digest(content)]

            uploaded = await _post_json(
                client,
                "/v1/workspace/blobs",
                {"blobs": [{"digest": _digest(content), "content": content}]},
            )
            assert uploaded["uploaded"] == 1

            second = await _post_json(
                client, "/v1/workspace/inventory", {"digests": [_digest(content), _digest(content)]}
            )
            assert second["missing"] == []

            response = await client.post(
                "/v1/validate",
                json=_validate_request(content),
                headers={"Dryv-Project-Session": "p1", "Dryv-Client-Session": "c1"},
            )
            assert response.status == 200, await response.text()
            body = await response.json()
            assert body["request_id"] == "sync-validate"
        finally:
            await client.close()

    asyncio.run(scenario())


def test_workspace_sync_rejects_corrupt_digest_upload_and_isolates_sessions() -> None:
    content = "version: dryv/v1alpha1\nsources: {}\npacks: {}\n"

    async def scenario() -> None:
        client = TestClient(TestServer(create_app(create_engine())))
        await client.start_server()
        try:
            corrupt = await client.post(
                "/v1/workspace/blobs",
                json={"blobs": [{"digest": _digest(content), "content": "different"}]},
                headers={"Dryv-Project-Session": "p1", "Dryv-Client-Session": "c1"},
            )
            assert corrupt.status == 400

            await _post_json(
                client,
                "/v1/workspace/blobs",
                {"blobs": [{"digest": _digest(content), "content": content}]},
            )
            isolated = await _post_json(
                client,
                "/v1/workspace/inventory",
                {"digests": [_digest(content)]},
                project="p2",
                client_id="c1",
            )
            assert isolated["missing"] == [_digest(content)]
        finally:
            await client.close()

    asyncio.run(scenario())
