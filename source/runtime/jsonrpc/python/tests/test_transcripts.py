import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from dryv_jsonrpc_runtime import (
    CallContext,
    Json,
    RpcError,
    ServerConfig,
    declared_failure,
    serve,
)

TRANSCRIPTS = Path(__file__).parents[2] / "transcripts"


def profile(user_id: str) -> Json:
    return {
        "id": user_id,
        "externalCustomerId": "c1",
        "displayName": "Ada",
        "status": "active",
        "createdAt": "2026-01-01T00:00:00Z",
    }


async def fixture(method: str, params: dict[str, Json], context: CallContext) -> Json:
    if method == "system.ping":
        return None
    if method not in ("users.get", "users.touch"):
        raise RpcError(-32601, f"method not found: {method}")
    user_id = params.get("id")
    if not isinstance(user_id, str):
        raise RpcError(-32602, "id is required")
    if method == "users.touch":
        context.emit("UserCreated", profile(user_id))
        return None
    if user_id != "u1":
        raise declared_failure("user_not_found", "user not found", user_id)
    return profile(user_id)


class Session:
    def __init__(self) -> None:
        self.sent: asyncio.Queue[str | None] = asyncio.Queue()
        self.received: asyncio.Queue[str] = asyncio.Queue()
        config = ServerConfig(daemon_version="0.1.0", token="fixture-token")
        self.task = asyncio.create_task(
            serve(fixture, self._lines(), self.received.put_nowait, config)
        )

    async def _lines(self) -> AsyncIterator[str]:
        while (line := await self.sent.get()) is not None:
            yield line

    async def receive(self) -> Json:
        value: Json = json.loads(await asyncio.wait_for(self.received.get(), 2))
        return value


def matches(expected: Json, actual: Json) -> bool:
    if isinstance(expected, dict) and isinstance(actual, dict):
        return expected.keys() == actual.keys() and all(
            (key == "message" and value == "*") or matches(value, actual[key])
            for key, value in expected.items()
        )
    return expected == actual


@pytest.mark.parametrize(
    "path", sorted(TRANSCRIPTS.glob("*.json")), ids=lambda p: p.stem
)
def test_transcript(path: Path) -> None:
    async def run() -> None:
        session = Session()
        for step in json.loads(path.read_text())["steps"]:
            if "send" in step:
                sent = step["send"]
                session.sent.put_nowait(
                    sent if isinstance(sent, str) else json.dumps(sent)
                )
            else:
                actual = await session.receive()
                assert matches(step["recv"], actual), actual
        session.sent.put_nowait(None)
        await asyncio.wait_for(session.task, 2)
        assert session.received.empty()

    asyncio.run(run())


def test_cancel_and_resume() -> None:
    async def slow(method: str, params: dict[str, Json], context: CallContext) -> Json:
        context.emit("Started", 1)
        await asyncio.sleep(30)
        return None

    async def run() -> None:
        sent: asyncio.Queue[str | None] = asyncio.Queue()
        received: asyncio.Queue[str] = asyncio.Queue()

        async def lines() -> AsyncIterator[str]:
            while (line := await sent.get()) is not None:
                yield line

        def send(method: str, params: Json, request_id: int | None = None) -> None:
            message: dict[str, Json] = {
                "jsonrpc": "2.0",
                "method": method,
                "params": params,
            }
            if request_id is not None:
                message["id"] = request_id
            sent.put_nowait(json.dumps(message))

        async def receive() -> str:
            return await asyncio.wait_for(received.get(), 2)

        config = ServerConfig(daemon_version="1", max_in_flight=1)
        task = asyncio.create_task(serve(slow, lines(), received.put_nowait, config))
        send("initialize", {"protocol_version": "1", "client": {"name": "t"}}, 1)
        await receive()
        send("work", {}, 2)
        assert '"seq":1' in await receive()
        send("work", {}, 3)
        assert '"code":1005' in await receive()
        send("subscribe", {"after": 0}, 4)
        assert '"truncated":false' in await receive()
        assert '"Started"' in await receive()
        send("cancel", {"id": 2})
        assert '"code":1001' in await receive()
        sent.put_nowait(None)
        await asyncio.wait_for(task, 2)

    asyncio.run(run())
