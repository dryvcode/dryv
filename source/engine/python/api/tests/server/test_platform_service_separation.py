from __future__ import annotations

import asyncio
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer
from dryv.engine.runtime import create_engine

import dryv.api
from dryv.api.registry import PackDescriptor
from dryv.api.server import create_app


def pack_descriptor() -> dict[str, object]:
    commit = "a" * 40
    return {
        "files": [{"path": "dryv.pack.yaml", "size": 90, "viewable": True}],
        "id": "inject/backend/nestjs",
        "key": "inject.backend.nestjs",
        "title": "NestJS Backend",
        "version": "0.6.0",
        "summary": "NestJS controllers.",
        "purpose": "backend",
        "layout": "inject",
        "languages": ["typescript"],
        "frameworks": ["nestjs"],
        "tags": ["backend"],
        "provides": [],
        "needs": ["schema.persistence"],
        "source": {
            "repository": "https://github.com/dryvcode/packs",
            "ref": commit,
            "root": "packs",
        },
        "path": "inject/backend/nestjs",
        "description": None,
        "readme": "# NestJS\n\nUse it.",
        "changelog": None,
        "commit": commit,
        "bundle": {
            "key": "packs/inject/backend/nestjs/bundle.tar.gz",
            "sha256": "b" * 64,
            "bytes": 10,
        },
        "publishedAt": "2026-11-07T00:00:00Z",
    }


async def _test_platform_routes_are_not_exposed_by_engine_api() -> None:
    client = TestClient(TestServer(create_app(create_engine(None))))
    await client.start_server()
    try:
        for path in (
            "/v1/registry/packs",
            "/v1/registry/publish",
            "/v1/knowledge/vocabulary",
            "/v1/knowledge/search?q=contract",
        ):
            missing_route = await client.get(path)
            assert missing_route.status == 404
    finally:
        await client.close()


def test_platform_registry_and_knowledge_routes_are_not_engine_routes() -> None:
    asyncio.run(_test_platform_routes_are_not_exposed_by_engine_api())


def test_pack_descriptor_remains_a_public_dryv_contract() -> None:
    parsed = PackDescriptor.model_validate(pack_descriptor())
    assert parsed.id == "inject/backend/nestjs"
    assert parsed.version == "0.6.0"
    assert parsed.bundle.sha256 == "b" * 64


def test_engine_api_has_no_platform_persistence() -> None:
    package = Path(dryv.api.__file__).parent
    assert not list((package / "storage").glob("*.py"))
    pyproject = (package.parents[2] / "pyproject.toml").read_text(encoding="utf-8")
    assert "psycopg" not in pyproject
