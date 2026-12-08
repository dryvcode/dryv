from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from dryv.engine.contracts.generation.templates import (
    RendererProvider,
    TemplateAnalysisRequest,
    TemplateAnalysisResult,
)
from dryv.engine.modules.generation.rendering import RendererPort, RendererRequest, RendererResponse
from dryv.engine.modules.generation.templates.analysis import validate_analysis
from dryv.engine.work_counters import count

from dryv.api.contracts.api import ApiTemplateServerInfo
from dryv.api.contracts.plugins.templates import ServerDescriptor, ServerKind
from dryv.api.plugins.templates import (
    TemplateServerClient,
    TemplateSession,
    load_server_descriptors,
)
from dryv.api.plugins.templates.stdio_client import (
    StdioTemplateServerClient,
    requested_transport,
)

_logger = logging.getLogger("dryv.api")


class TemplateRendererConfigurationError(RuntimeError):
    pass


class _NoSession:
    """A stdio server has no WebSocket session to hold."""

    async def close(self) -> None:
        return None


@dataclass(slots=True)
class _RendererConnection:
    client: TemplateServerClient | StdioTemplateServerClient
    session: TemplateSession | _NoSession
    transport: str = "http"


@dataclass(frozen=True, slots=True)
class _RendererDescriptor:
    source: Path
    descriptor: ServerDescriptor


class TemplateRendererAdapter(RendererPort):
    """Bridge Engine renderer requests to versioned Dryv template servers."""

    def __init__(self, descriptors: dict[str, _RendererDescriptor]) -> None:
        self._descriptors = dict(descriptors)
        self._connections: dict[str, _RendererConnection] = {}
        self._lock = asyncio.Lock()

    @classmethod
    def from_descriptor_paths(cls, paths: Iterable[str | Path]) -> TemplateRendererAdapter:
        descriptors: dict[str, _RendererDescriptor] = {}
        for raw_path in paths:
            path = Path(raw_path).resolve()
            for descriptor in load_server_descriptors(path):
                if descriptor.kind is not ServerKind.TEMPLATE_SERVER:
                    _logger.debug(
                        "Ignoring non-template server %s from %s",
                        descriptor.name,
                        path,
                        extra={"scope": "Renderer"},
                    )
                    continue
                if descriptor.name in descriptors:
                    raise TemplateRendererConfigurationError(
                        f"duplicate template server descriptor for renderer {descriptor.name!r}"
                    )
                descriptors[descriptor.name] = _RendererDescriptor(
                    source=path,
                    descriptor=descriptor,
                )
                _logger.debug(
                    "Configured renderer %s from %s",
                    descriptor.name,
                    path,
                    extra={"scope": "Renderer"},
                )
        return cls(descriptors)

    @property
    def renderers(self) -> tuple[str, ...]:
        return tuple(sorted(self._descriptors))

    @property
    def connected_servers(self) -> tuple[ApiTemplateServerInfo, ...]:
        servers: list[ApiTemplateServerInfo] = []
        for renderer in sorted(self._connections):
            connection = self._connections[renderer]
            descriptor = connection.client.descriptor
            info = connection.client.info
            servers.append(
                ApiTemplateServerInfo(
                    kind=info.kind,
                    name=info.name,
                    version=info.version,
                    protocol_version=info.protocol_version,
                    ready=info.ready,
                    url=descriptor.url,
                    websocket_url=info.websocket_url,
                    session_url=info.session_url,
                    capabilities=info.capabilities,
                )
            )
        return tuple(servers)

    async def connect_all(self) -> tuple[ApiTemplateServerInfo, ...]:
        """Connect every configured Template Server and return live discovery metadata."""

        try:
            async with self._lock:
                for renderer in self.renderers:
                    await self._connection(renderer)
                return self.connected_servers
        except Exception:
            await self.close()
            raise

    async def provider(self, renderer: str) -> RendererProvider:
        async with self._lock:
            connection = await self._connection(renderer)
            info = connection.client.info
            return RendererProvider(
                name=info.name,
                version=info.version,
                analysis="analysis.v1alpha1" in info.capabilities,
                strict="render.snapshot.strict" in info.capabilities,
                hermetic="render.hermetic" in info.capabilities,
            )

    async def analyze(self, request: TemplateAnalysisRequest) -> TemplateAnalysisResult:
        # The lock guards connecting only; the HTTP client serves concurrent requests.
        async with self._lock:
            connection = await self._connection(request.snapshot.provider.name)
        if "analysis.v1alpha1" not in connection.client.info.capabilities:
            raise TemplateRendererConfigurationError("renderer analysis unsupported")
        count(f"renderer.{request.snapshot.provider.name}.{connection.transport}.analysis")
        result = await connection.client.analyze(request)
        validate_analysis(request.snapshot, result)
        return result

    async def render(self, request: RendererRequest) -> RendererResponse:
        try:
            async with self._lock:
                connection = await self._connection(request.snapshot.provider.name)
            if "render.snapshot.strict" not in connection.client.info.capabilities:
                raise TemplateRendererConfigurationError(
                    "renderer strict snapshot generation unsupported"
                )
            count(f"renderer.{request.snapshot.provider.name}.{connection.transport}.render")
            response = await connection.client.render_snapshot(request)
            if response.identity != request.identity or response.request_id != request.request_id:
                raise TemplateRendererConfigurationError(
                    "renderer returned a different request or snapshot identity"
                )
            return response
        except Exception as exc:
            _logger.error(
                "Renderer %s failed template=%s request=%s — %s",
                request.snapshot.provider.name,
                request.snapshot.root,
                request.request_id,
                str(exc) or type(exc).__name__,
                exc_info=_logger.isEnabledFor(logging.DEBUG),
                extra={"scope": "Renderer"},
            )
            raise

    async def close(self) -> None:
        async with self._lock:
            connections = list(self._connections.values())
            self._connections.clear()
            for connection in connections:
                try:
                    await connection.session.close()
                finally:
                    await connection.client.close()
                    _logger.debug(
                        "Renderer connection closed name=%s",
                        connection.client.info.name,
                        extra={"scope": "Renderer"},
                    )

    async def _connection(self, renderer: str) -> _RendererConnection:
        existing = self._connections.get(renderer)
        if existing is not None:
            client = existing.client
            if not isinstance(client, StdioTemplateServerClient) or client.alive:
                return existing
            # A stdio server that exited is started again; requests that were in flight already failed.
            _logger.warning(
                "Renderer %s exited; starting it again",
                renderer,
                extra={"scope": "Renderer"},
            )
            del self._connections[renderer]
            await client.close()

        configured = self._descriptors.get(renderer)
        if configured is None:
            available = ", ".join(self.renderers) or "none"
            raise TemplateRendererConfigurationError(
                f"renderer {renderer!r} is not configured; available renderers: {available}"
            )

        _logger.debug(
            "Connecting renderer %s",
            renderer,
            extra={"scope": "Renderer"},
        )
        if (
            requested_transport() == "stdio"
            and configured.descriptor.stdio_command
            and _is_local(configured.descriptor.url)
        ):
            stdio = await StdioTemplateServerClient.connect(
                configured.descriptor, cwd=configured.source.parent
            )
            if stdio.info.name != renderer:
                await stdio.close()
                raise TemplateRendererConfigurationError(
                    f"template server {configured.source} resolved renderer {stdio.info.name!r}, expected {renderer!r}"
                )
            connection = _RendererConnection(client=stdio, session=_NoSession(), transport="stdio")
            self._connections[renderer] = connection
            _logger.debug(
                "Renderer ready name=%s version=%s transport=stdio",
                stdio.info.name,
                stdio.info.version,
                extra={"scope": "Renderer"},
            )
            return connection
        client = await TemplateServerClient.connect(
            configured.source,
            descriptor=configured.descriptor,
        )
        if client.info.name != renderer:
            await client.close()
            raise TemplateRendererConfigurationError(
                f"template server descriptor {configured.source} resolved renderer {client.info.name!r}, expected {renderer!r}"
            )
        try:
            session = await client.open_session()
        except Exception:
            await client.close()
            raise
        connection = _RendererConnection(client=client, session=session)
        self._connections[renderer] = connection
        _logger.debug(
            "Renderer ready name=%s version=%s",
            client.info.name,
            client.info.version,
            extra={"scope": "Renderer"},
        )
        return connection


def _is_local(url: str) -> bool:
    """A server on this machine may be started over stdio; a remote url is always reached over HTTP."""
    return urlparse(url).hostname in ("127.0.0.1", "localhost", "::1")


def default_template_server_descriptor_paths() -> tuple[Path, ...]:
    """Return source-checkout server registry with source-runnable commands."""

    for parent in Path(__file__).resolve().parents:
        candidate = parent / "source" / "engine" / "python" / "api" / "dryv.server.yaml"
        if candidate.is_file():
            return (candidate,)
    return ()
