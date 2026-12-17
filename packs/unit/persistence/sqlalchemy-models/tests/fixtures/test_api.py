"""The generated router, service and use cases working together over HTTP."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

import httpx
import pytest_asyncio
from fastapi import FastAPI, Request
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from dryv_entities.models.base import Base
from dryv_entities.models.drafts_draft import DraftsDraftEntity
from dryv_entities.models.drafts_workspace import DraftsWorkspaceEntity
from dryv_entities.usecases.drafts_flex_drafts import FlexDraftsUseCase
from dryv_entities.usecases.drafts_get_draft import GetDraftUseCase
from dryv_entities.usecases.drafts_keyset_drafts import KeysetDraftsUseCase
from dryv_entities.usecases.drafts_my_drafts import MyDraftsUseCase
from dryv_entities.usecases.drafts_recent_drafts import RecentDraftsUseCase
from dryv_entities.usecases.drafts_search_drafts import SearchDraftsUseCase
from dryv_entities.usecases.drafts_status_counts import StatusCountsUseCase
from dryv_entities.usecases.drafts_statuses import StatusesUseCase
from api.routers.drafts_drafts import Caller, DraftsDraftsServiceImpl, build_drafts_drafts_router

W1 = uuid4()


@pytest_asyncio.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    engine = create_async_engine("sqlite+aiosqlite://").execution_options(schema_translate_map={"drafts": None})
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions: async_sessionmaker[Any] = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions() as session:
        session.add(DraftsWorkspaceEntity(id=W1, name="Main"))
        for title in ("alpha", "beta", "gamma"):
            session.add(DraftsDraftEntity(id=uuid4(), title=title, status="open", score=1, workspace_id=W1))
        await session.commit()
    service = DraftsDraftsServiceImpl(
        FlexDraftsUseCase(sessions), GetDraftUseCase(sessions), KeysetDraftsUseCase(sessions),
        MyDraftsUseCase(sessions), RecentDraftsUseCase(sessions), SearchDraftsUseCase(sessions),
        StatusCountsUseCase(sessions), StatusesUseCase(sessions),
    )
    app = FastAPI()

    @app.middleware("http")
    async def authenticate(request: Request, call_next: Any) -> Any:
        if request.headers.get("x-workspace"):
            request.state.caller = Caller(
                trusted={"#/policies/drafts.SignedIn": {"workspace": request.headers["x-workspace"]}}
            )
        return await call_next(request)

    app.include_router(build_drafts_drafts_router(service))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http:
        yield http
    await engine.dispose()


async def test_a_paged_read_answers_with_its_envelope(client: httpx.AsyncClient) -> None:
    response = await client.post("/drafts", json={"limit": 2})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3 and [row["title"] for row in body["items"]] == ["alpha", "beta"]


async def test_a_failure_keeps_its_status_and_code(client: httpx.AsyncClient) -> None:
    response = await client.post("/drafts/get", json={"id": str(uuid4())})
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "DRAFT_MISSING"


async def test_scope_needs_the_caller_the_app_authenticated(client: httpx.AsyncClient) -> None:
    assert (await client.post("/drafts/mine", json={})).status_code == 403
    response = await client.post("/drafts/mine", json={}, headers={"x-workspace": str(W1)})
    assert response.status_code == 200 and len(response.json()) == 3
