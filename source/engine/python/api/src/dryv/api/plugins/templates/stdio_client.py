"""A Template Server reached over a child process's standard input and output.

No port, no discovery race and no HTTP framing. The frames are `REQ <id> <op> <bytes>` and
`RES <id> <ok|err> <bytes>`, each followed by a body and a newline. Requests may overlap: answers are matched
by id, and a server answers in arrival order.
"""

from __future__ import annotations

import asyncio
import json
from asyncio.subprocess import PIPE, Process
from pathlib import Path

from dryv.engine.contracts.generation.templates import (
    TemplateAnalysisRequest,
    TemplateAnalysisResult,
    TemplateRenderRequest,
    TemplateRenderResult,
)

from dryv.api.contracts.plugins.templates import (
    TEMPLATE_PROTOCOL_VERSION,
    ServerDescriptor,
    ServerInfo,
    ServerKind,
)

from .client import TemplateServerRequestError, request_timeout_seconds
from .process import TemplateServerLaunchError, _template_server_environment
from .runtimes import server_commands

_STREAM_LIMIT = 1 << 30


class StdioTemplateServerClient:
    def __init__(self, descriptor: ServerDescriptor, info: ServerInfo, process: Process) -> None:
        self.descriptor = descriptor
        self.info = info
        self._process = process
        self._next_id = 0
        self._pending: dict[int, asyncio.Future[str]] = {}
        self._reader = asyncio.create_task(self._read_responses())

    @classmethod
    async def connect(cls, descriptor: ServerDescriptor, *, cwd: Path) -> StdioTemplateServerClient:
        """Start the server with the first runtime that can run it."""
        commands = server_commands(descriptor)
        failures: list[str] = []
        for command in commands:
            try:
                return await cls._start(descriptor, command, cwd=cwd)
            except (
                TemplateServerLaunchError,
                TemplateServerRequestError,
                ValueError,
                KeyError,
            ) as exc:
                if len(commands) == 1:
                    raise
                failures.append(f"{command[0]}: {exc}")
        raise TemplateServerLaunchError(
            f"could not start template server {descriptor.name!r}; tried " + "; ".join(failures)
        )

    @classmethod
    async def _start(
        cls, descriptor: ServerDescriptor, command: tuple[str, ...], *, cwd: Path
    ) -> StdioTemplateServerClient:
        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                cwd=str(cwd),
                env=_template_server_environment(),
                stdin=PIPE,
                stdout=PIPE,
                limit=_STREAM_LIMIT,
            )
        except OSError as exc:
            raise TemplateServerLaunchError(f"could not start {command[0]!r}: {exc}") from exc
        placeholder = ServerInfo(
            kind=ServerKind.TEMPLATE_SERVER,
            name=descriptor.name,
            version="0",
            protocol_version="pending",
            ready=True,
            websocket_url=None,
            session_url=None,
            capabilities=(),
        )
        client = cls(descriptor, placeholder, process)
        try:
            body = json.loads(await client._request("info", ""))
            if body.get("ready") is not True:
                raise TemplateServerLaunchError(f"template server {descriptor.name!r} is not ready")
            if body["protocolVersion"] != TEMPLATE_PROTOCOL_VERSION:
                raise TemplateServerLaunchError(
                    f"unsupported template protocol {body['protocolVersion']!r}"
                )
            client.info = ServerInfo(
                kind=ServerKind.TEMPLATE_SERVER,
                name=str(body["name"]),
                version=str(body["version"]),
                protocol_version=str(body["protocolVersion"]),
                ready=True,
                websocket_url=None,
                session_url=None,
                capabilities=tuple(str(item) for item in body["capabilities"]),
            )
        except BaseException:
            await client.close()
            raise
        return client

    @property
    def alive(self) -> bool:
        return not self._reader.done() and self._process.returncode is None

    async def _read_responses(self) -> None:
        stream = self._process.stdout
        assert stream is not None
        try:
            while True:
                header = await stream.readline()
                if not header:
                    break
                parts = header.decode("ascii").split()
                if len(parts) != 4 or parts[0] != "RES":
                    raise TemplateServerRequestError(f"malformed response header {header[:80]!r}")
                if parts[2] not in ("ok", "err"):
                    raise TemplateServerRequestError("invalid response status")
                if not parts[3].isascii() or not parts[3].isdecimal():
                    raise TemplateServerRequestError("invalid response byte count")
                size = int(parts[3])
                data = await stream.readexactly(size + 1)
                if data[-1:] != b"\n":
                    raise TemplateServerRequestError("response body must end with a newline")
                body = data[:-1].decode("utf-8")
                future = self._pending.pop(int(parts[1]), None)
                if future is None or future.done():
                    continue
                if parts[2] == "ok":
                    future.set_result(body)
                else:
                    future.set_exception(
                        TemplateServerRequestError(f"Template Server request failed: {body[:2000]}")
                    )
        except (asyncio.IncompleteReadError, TemplateServerRequestError, ValueError) as exc:
            error = (
                exc
                if isinstance(exc, TemplateServerRequestError)
                else TemplateServerRequestError(f"malformed template response: {exc}")
            )
            self._fail_pending(error)
            return
        self._fail_pending(
            TemplateServerRequestError(
                f"template server {self.descriptor.name!r} exited with code {self._process.returncode}"
            )
        )

    def _fail_pending(self, exc: BaseException) -> None:
        pending, self._pending = self._pending, {}
        for future in pending.values():
            if not future.done():
                future.set_exception(exc)

    async def _request(self, op: str, body: str) -> str:
        stdin = self._process.stdin
        if stdin is None or stdin.is_closing() or self._reader.done():
            raise TemplateServerRequestError(
                f"template server {self.descriptor.name!r} is not running"
            )
        self._next_id += 1
        request_id = self._next_id
        future: asyncio.Future[str] = asyncio.get_running_loop().create_future()
        self._pending[request_id] = future
        data = body.encode("utf-8")
        try:
            stdin.write(f"REQ {request_id} {op} {len(data)}\n".encode("ascii") + data + b"\n")
            await stdin.drain()
            return await asyncio.wait_for(future, timeout=request_timeout_seconds())
        except BaseException:
            self._pending.pop(request_id, None)
            if not future.done():
                future.cancel()
            raise

    async def analyze(self, request: TemplateAnalysisRequest) -> TemplateAnalysisResult:
        text = await self._request("analysis", request.model_dump_json())
        return TemplateAnalysisResult.model_validate_json(text)

    async def render_snapshot(self, request: TemplateRenderRequest) -> TemplateRenderResult:
        text = await self._request("render", request.model_dump_json())
        return TemplateRenderResult.model_validate_json(text)

    async def close(self) -> None:
        stdin = self._process.stdin
        if stdin is not None and not stdin.is_closing():
            stdin.close()
        try:
            await asyncio.wait_for(self._process.wait(), timeout=2.0)
        except TimeoutError:
            self._process.kill()
            await self._process.wait()
        self._reader.cancel()
        await asyncio.gather(self._reader, return_exceptions=True)
        self._fail_pending(TemplateServerRequestError("template server closed"))
