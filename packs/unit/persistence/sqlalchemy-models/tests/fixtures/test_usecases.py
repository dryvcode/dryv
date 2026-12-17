"""Run the generated use cases against an in-memory SQLite database."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from dryv_entities.models.base import Base
from dryv_entities.models.drafts_draft import DraftsDraftEntity
from dryv_entities.models.drafts_workspace import DraftsWorkspaceEntity
from dryv_entities.usecases.drafts_flex_drafts import FlexDraftsUseCase, FlexDraftsUseCaseInput
from dryv_entities.usecases.drafts_get_draft import GetDraftUseCase, GetDraftUseCaseInput
from dryv_entities.usecases.drafts_keyset_drafts import KeysetDraftsUseCase, KeysetDraftsUseCaseInput
from dryv_entities.usecases.drafts_my_drafts import MyDraftsUseCase, MyDraftsUseCaseInput
from dryv_entities.usecases.drafts_recent_drafts import RecentDraftsUseCase, RecentDraftsUseCaseInput
from dryv_entities.usecases.drafts_search_drafts import SearchDraftsUseCase, SearchDraftsUseCaseInput
from dryv_entities.usecases.drafts_status_counts import StatusCountsUseCase, StatusCountsUseCaseInput
from dryv_entities.usecases.drafts_statuses import StatusesUseCase, StatusesUseCaseInput
from dryv_entities.usecases.support import UseCaseError


@dataclass(frozen=True)
class Anyone:
    trusted: dict[str, dict[str, str | int | bool]]


NOBODY = Anyone(trusted={})
POLICY = "#/policies/drafts.SignedIn"
W1 = uuid4()
W2 = uuid4()


@pytest_asyncio.fixture
async def sessions() -> AsyncIterator[async_sessionmaker[Any]]:
    engine: AsyncEngine = create_async_engine("sqlite+aiosqlite://").execution_options(
        schema_translate_map={"drafts": None}
    )
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        session.add_all([DraftsWorkspaceEntity(id=W1, name="Main"), DraftsWorkspaceEntity(id=W2, name="Other")])
        for title, status, score, workspace in [
            ("alpha", "open", 5, W1), ("beta", "open", 1, W1), ("gamma", "closed", None, W1),
            ("delta", "open", 9, W1), ("a_b%", "closed", 3, W1), ("zeta", "open", 1, W2),
        ]:
            session.add(DraftsDraftEntity(id=uuid4(), title=title, status=status, score=score, workspace_id=workspace))
        await session.commit()
    yield factory
    await engine.dispose()


async def test_filters_orders_and_pages(sessions: async_sessionmaker[Any]) -> None:
    use = SearchDraftsUseCase(sessions)
    everything = await use.execute(SearchDraftsUseCaseInput(), NOBODY)
    assert everything["total"] == 6 and everything["size"] == 10
    assert [row["title"] for row in everything["items"]] == ["a_b%", "alpha", "beta", "delta", "gamma", "zeta"]
    page = await use.execute(SearchDraftsUseCaseInput(limit=2, offset=1), NOBODY)
    assert [row["title"] for row in page["items"]] == ["alpha", "beta"] and page["start"] == 1
    assert (await use.execute(SearchDraftsUseCaseInput(limit=500), NOBODY))["size"] == 50
    assert (await use.execute(SearchDraftsUseCaseInput(title="_"), NOBODY))["total"] == 1
    assert (await use.execute(SearchDraftsUseCaseInput(statuses=["closed"]), NOBODY))["total"] == 2
    assert (await use.execute(SearchDraftsUseCaseInput(statuses=[]), NOBODY))["total"] == 0
    got = await use.execute(SearchDraftsUseCaseInput(score=5), NOBODY)
    assert [row["title"] for row in got["items"]] == ["alpha", "delta"]
    assert (await use.execute(SearchDraftsUseCaseInput(score=5, statuses=["open"], title="l"), NOBODY))["total"] == 2


async def test_one_row_or_the_declared_failure(sessions: async_sessionmaker[Any]) -> None:
    found = await SearchDraftsUseCase(sessions).execute(SearchDraftsUseCaseInput(title="beta"), NOBODY)
    use = GetDraftUseCase(sessions)
    assert (await use.execute(GetDraftUseCaseInput(id=found["items"][0]["id"]), NOBODY))["title"] == "beta"
    with pytest.raises(UseCaseError) as caught:
        await use.execute(GetDraftUseCaseInput(id=uuid4()), NOBODY)
    assert caught.value.status == 404


async def test_most_bounds_an_unpaged_list(sessions: async_sessionmaker[Any]) -> None:
    rows = await RecentDraftsUseCase(sessions).execute(RecentDraftsUseCaseInput(), NOBODY)
    assert [row["title"] for row in rows] == ["zeta", "gamma", "delta", "beta", "alpha", "a_b%"][:5]


async def test_grouped_and_distinct_reads(sessions: async_sessionmaker[Any]) -> None:
    rows = await StatusCountsUseCase(sessions).execute(StatusCountsUseCaseInput(), NOBODY)
    assert rows == [{"status": "closed", "drafts": 2, "best": 3}, {"status": "open", "drafts": 4, "best": 9}]
    assert await StatusesUseCase(sessions).execute(StatusesUseCaseInput(), NOBODY) == [
        {"status": "closed"}, {"status": "open"},
    ]


async def test_dynamic_sort_search_and_select(sessions: async_sessionmaker[Any]) -> None:
    use = FlexDraftsUseCase(sessions)
    assert (await use.execute(FlexDraftsUseCaseInput(sort="-title"), NOBODY))[0]["title"] == "zeta"
    assert [r["title"] for r in await use.execute(FlexDraftsUseCaseInput(q="ALP"), NOBODY)] == ["alpha"]
    assert list((await use.execute(FlexDraftsUseCaseInput(select=["title"]), NOBODY))[0]) == ["title"]
    for bad in (FlexDraftsUseCaseInput(sort="id"), FlexDraftsUseCaseInput(select=["nope"])):
        with pytest.raises(UseCaseError) as caught:
            await use.execute(bad, NOBODY)
        assert caught.value.status == 400


async def test_keyset_walks_every_row_once(sessions: async_sessionmaker[Any]) -> None:
    use = KeysetDraftsUseCase(sessions)
    seen: list[str] = []
    after: str | None = None
    for _ in range(6):
        page = await use.execute(KeysetDraftsUseCaseInput(limit=2, after=after), NOBODY)
        seen += [row["title"] for row in page["items"]]
        if page["next"] is None:
            break
        after = page["next"]
    assert seen == ["a_b%", "alpha", "beta", "delta", "gamma", "zeta"]
    with pytest.raises(UseCaseError):
        await use.execute(KeysetDraftsUseCaseInput(after="###"), NOBODY)


async def test_record_scope_follows_the_caller(sessions: async_sessionmaker[Any]) -> None:
    use = MyDraftsUseCase(sessions)
    mine = await use.execute(MyDraftsUseCaseInput(), Anyone(trusted={POLICY: {"workspace": str(W2)}}))
    assert [row["title"] for row in mine] == ["zeta"]
    for caller in (NOBODY, Anyone(trusted={POLICY: {"workspace": " "}})):
        with pytest.raises(UseCaseError) as caught:
            await use.execute(MyDraftsUseCaseInput(), caller)
        assert caught.value.status == 403
