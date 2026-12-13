"""One session per connection: handshake, dispatch, Events, progress and cancellation."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import IO

from dryv_jsonrpc_runtime import errors
from dryv_jsonrpc_runtime.errors import Json, RpcError

PROTOCOL_VERSION = "1"
MAX_LINE_BYTES = 16 * 1024 * 1024
RETAINED_EVENTS = 1024

Write = Callable[[str], None]
Handler = Callable[[str, dict[str, Json], "CallContext"], Awaitable[Json]]


@dataclass(frozen=True)
class _Event:
    seq: int
    name: str
    scope: str | None
    payload: Json


@dataclass(frozen=True)
class _Filter:
    events: frozenset[str] | None = None
    scopes: frozenset[str] | None = None

    def follows(self, event: _Event) -> bool:
        if self.events is not None and event.name not in self.events:
            return False
        return self.scopes is None or event.scope is None or event.scope in self.scopes


class EventHub:
    """The daemon's Events, numbered in order and retained for resuming."""

    def __init__(self) -> None:
        self.epoch = f"{os.getpid()}-{os.urandom(4).hex()}"
        self.seq = 0
        self._retained: deque[_Event] = deque(maxlen=RETAINED_EVENTS)
        self._watching: dict[Write, _Filter] = {}

    def publish(
        self,
        name: str,
        payload: Json,
        *,
        scope: str | None = None,
        caller: Write | None = None,
    ) -> None:
        self.seq += 1
        event = _Event(self.seq, name, scope, payload)
        self._retained.append(event)
        targets = [
            write for write, wanted in self._watching.items() if wanted.follows(event)
        ]
        if caller is not None and caller not in self._watching:
            targets.append(caller)
        for write in targets:
            write(_notification(event))

    def subscribe(
        self, write: Write, wanted: _Filter, after: int | None, epoch: str | None
    ) -> tuple[Json, list[str]]:
        truncated = False
        replay: list[str] = []
        if after is not None:
            oldest = self._retained[0].seq if self._retained else self.seq + 1
            truncated = (
                epoch is not None and epoch != self.epoch
            ) or after + 1 < oldest
            replay = [
                _notification(event)
                for event in self._retained
                if event.seq > after and wanted.follows(event)
            ]
        self._watching[write] = wanted
        return {"epoch": self.epoch, "seq": self.seq, "truncated": truncated}, replay

    def remove(self, write: Write) -> None:
        self._watching.pop(write, None)


class CallContext:
    """What a handler gets besides its params."""

    def __init__(
        self, request_id: int | str, client: str, write: Write, hub: EventHub
    ) -> None:
        self.id = request_id
        self.client = client
        self._write = write
        self._hub = hub

    def emit(self, name: str, payload: Json, *, scope: str | None = None) -> None:
        self._hub.publish(name, payload, scope=scope, caller=self._write)

    def progress(
        self,
        *,
        message: str | None = None,
        done: int | None = None,
        total: int | None = None,
    ) -> None:
        params: dict[str, Json] = {"id": self.id}
        for key, value in (("message", message), ("done", done), ("total", total)):
            if value is not None:
                params[key] = value
        self._write(_encode({"jsonrpc": "2.0", "method": "progress", "params": params}))


@dataclass
class ServerConfig:
    daemon_version: str
    token: str | None = None
    max_in_flight: int = 64


def _encode(message: dict[str, Json]) -> str:
    return json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n"


def _notification(event: _Event) -> str:
    params: dict[str, Json] = {
        "event": event.name,
        "seq": event.seq,
        "payload": event.payload,
    }
    if event.scope is not None:
        params["scope"] = event.scope
    return _encode({"jsonrpc": "2.0", "method": "event", "params": params})


def _result(request_id: Json, result: Json) -> str:
    return _encode({"jsonrpc": "2.0", "id": request_id, "result": result})


def _failed(request_id: Json, error: RpcError) -> str:
    return _encode({"jsonrpc": "2.0", "id": request_id, "error": error.to_json()})


def _strings(value: Json) -> frozenset[str] | None:
    if value is None:
        return None
    if not isinstance(value, list):
        raise RpcError(errors.INVALID_PARAMS, "invalid params")
    names = [item for item in value if isinstance(item, str)]
    if len(names) != len(value):
        raise RpcError(errors.INVALID_PARAMS, "invalid params")
    return frozenset(names)


class _Session:
    def __init__(
        self, handler: Handler, write: Write, config: ServerConfig, hub: EventHub
    ) -> None:
        self.handler = handler
        self.write = write
        self.config = config
        self.hub = hub
        self.client: str | None = None
        self.running: dict[int | str, asyncio.Task[None]] = {}

    def receive(self, line: str) -> bool:
        """Handles one line; False closes the session."""
        try:
            message: Json = json.loads(line)
        except ValueError:
            self.write(_failed(None, RpcError(errors.PARSE_ERROR, "parse error")))
            return True
        if not isinstance(message, dict):
            self.write(
                _failed(None, RpcError(errors.INVALID_REQUEST, "invalid request"))
            )
            return True
        method = message.get("method")
        if not isinstance(method, str):
            return True
        raw = message.get("params")
        params = raw if isinstance(raw, dict) else {}
        request_id = message.get("id")
        if method == "cancel":
            target = params.get("id")
            if isinstance(target, int | str) and target in self.running:
                self.running[target].cancel()
            return True
        if not isinstance(request_id, int | str):
            return True  # notifications, including `initialized`, need no answer
        if method == "initialize":
            return self._initialize(request_id, params)
        try:
            self._request(request_id, method, params)
        except RpcError as error:
            self.write(_failed(request_id, error))
        return True

    def _initialize(self, request_id: int | str, params: dict[str, Json]) -> bool:
        if self.config.token is not None and params.get("token") != self.config.token:
            self.write(
                _failed(request_id, RpcError(errors.UNAUTHORIZED, "unauthorized"))
            )
            return False
        client = params.get("client")
        name = client.get("name") if isinstance(client, dict) else None
        version = params.get("protocol_version")
        if not isinstance(name, str) or not isinstance(version, str):
            self.write(
                _failed(request_id, RpcError(errors.INVALID_PARAMS, "invalid params"))
            )
            return True
        if version != PROTOCOL_VERSION:
            message = f"daemon speaks protocol {PROTOCOL_VERSION}"
            self.write(_failed(request_id, RpcError(errors.PROTOCOL_MISMATCH, message)))
            return False
        self.client = name
        capabilities: dict[str, Json] = dict.fromkeys(
            ("events", "progress", "cancel", "resume"), True
        )
        self.write(
            _result(
                request_id,
                {
                    "protocol_version": PROTOCOL_VERSION,
                    "daemon_version": self.config.daemon_version,
                    "capabilities": capabilities,
                },
            )
        )
        return True

    def _request(
        self, request_id: int | str, method: str, params: dict[str, Json]
    ) -> None:
        if self.client is None:
            raise RpcError(errors.NOT_INITIALIZED, "not initialized")
        if method.startswith("agent."):
            raise RpcError(errors.NOT_AVAILABLE, "not available")
        if method == "subscribe":
            after = params.get("after")
            epoch = params.get("epoch")
            if not isinstance(after, int | None) or not isinstance(epoch, str | None):
                raise RpcError(errors.INVALID_PARAMS, "invalid params")
            wanted = _Filter(
                _strings(params.get("events")), _strings(params.get("scopes"))
            )
            result, replay = self.hub.subscribe(self.write, wanted, after, epoch)
            self.write(_result(request_id, result))
            for line in replay:
                self.write(line)
            return
        if len(self.running) >= self.config.max_in_flight:
            raise RpcError(errors.BUSY, "too many requests in flight")
        context = CallContext(request_id, self.client, self.write, self.hub)
        task = asyncio.create_task(self._run(request_id, method, params, context))
        self.running[request_id] = task
        task.add_done_callback(lambda done: self._finished(request_id, done))

    async def _run(
        self,
        request_id: int | str,
        method: str,
        params: dict[str, Json],
        context: CallContext,
    ) -> None:
        try:
            self.write(_result(request_id, await self.handler(method, params, context)))
        except RpcError as error:
            self.write(_failed(request_id, error))
        except Exception as error:  # noqa: BLE001 - a handler bug must not end the session
            print(f"{method} failed: {error!r}", file=sys.stderr)
            self.write(
                _failed(request_id, RpcError(errors.INTERNAL_ERROR, "internal error"))
            )

    def _finished(self, request_id: int | str, task: asyncio.Task[None]) -> None:
        self.running.pop(request_id, None)
        if task.cancelled():
            self.write(_failed(request_id, RpcError(errors.CANCELLED, "cancelled")))


async def serve(
    handler: Handler,
    lines: AsyncIterator[str],
    write: Write,
    config: ServerConfig,
    hub: EventHub | None = None,
) -> None:
    """Serves one session until the lines end, then cancels its requests."""
    session = _Session(handler, write, config, hub or EventHub())
    try:
        async for line in lines:
            if line.strip() and not session.receive(line):
                break
    finally:
        session.hub.remove(write)
        tasks = list(session.running.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def _stdin_lines(stream: IO[bytes]) -> AsyncIterator[str]:
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=64)

    def read() -> None:
        while True:
            line = stream.readline(MAX_LINE_BYTES + 1)
            if len(line) > MAX_LINE_BYTES:
                line = b""  # an oversized line ends the session
            asyncio.run_coroutine_threadsafe(queue.put(line), loop).result()
            if not line:
                return

    # A daemon thread, so a session the server closes does not wait for more input.
    threading.Thread(target=read, daemon=True).start()
    while line := await queue.get():
        yield line.decode("utf-8", errors="replace").rstrip("\r\n")


async def serve_stdio(
    handler: Handler, config: ServerConfig, hub: EventHub | None = None
) -> None:
    """Serves stdin and stdout. Anything else the process prints goes to stderr."""
    output = sys.stdout.buffer
    sys.stdout = sys.stderr

    def write(line: str) -> None:
        output.write(line.encode("utf-8"))
        output.flush()

    await serve(handler, _stdin_lines(sys.stdin.buffer), write, config, hub)
