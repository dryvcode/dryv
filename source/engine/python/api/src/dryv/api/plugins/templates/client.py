"""Client for one discovered template server."""

from __future__ import annotations

import os
from pathlib import Path
from types import TracebackType
from uuid import uuid4

import aiohttp
import httpx
from dryv.engine.contracts.generation.templates import (
    TemplateAnalysisRequest,
    TemplateAnalysisResult,
    TemplateRenderRequest,
    TemplateRenderResult,
)

from dryv.api.contracts.plugins.templates import (
    ServerDescriptor,
    ServerInfo,
    SessionOpenRequest,
)

from .discovery import (
    discover_server,
    load_server_descriptors,
)
from .encoding import encode_session_open_request
from .parsers import parse_session_open_response
from .session import TemplateSession

_JSON_HEADERS = httpx.Headers([("content-type", "application/json")])


_ERROR_BODY_LIMIT = 2000


class TemplateServerRequestError(RuntimeError):
    """A Template Server rejected a request; carries the server's explanation."""


def _raise_for_status(response: httpx.Response, operation: str) -> None:
    if response.is_success:
        return
    body = response.text.strip()[:_ERROR_BODY_LIMIT]
    raise TemplateServerRequestError(
        f"Template Server {operation} failed with HTTP {response.status_code}: {body}"
    )


def _raise_for_aiohttp_status(status: int, text: str, operation: str) -> None:
    if 200 <= status < 300:
        return
    raise TemplateServerRequestError(
        f"Template Server {operation} failed with HTTP {status}: {text.strip()[:_ERROR_BODY_LIMIT]}"
    )


REQUEST_TIMEOUT_ENV = "DRYV_TEMPLATE_SERVER_TIMEOUT_SECONDS"
_DEFAULT_REQUEST_TIMEOUT_SECONDS = 60.0


def request_timeout_seconds() -> float:
    """How long one analysis or render request to a Template Server may take (default 60 s).

    Raise it with DRYV_TEMPLATE_SERVER_TIMEOUT_SECONDS for a template whose closure is very large."""
    raw = os.environ.get(REQUEST_TIMEOUT_ENV, "").strip()
    try:
        value = float(raw) if raw else _DEFAULT_REQUEST_TIMEOUT_SECONDS
    except ValueError:
        return _DEFAULT_REQUEST_TIMEOUT_SECONDS
    return value if value > 0 else _DEFAULT_REQUEST_TIMEOUT_SECONDS


class TemplateServerClient:
    def __init__(
        self,
        descriptor: ServerDescriptor,
        info: ServerInfo,
        http: httpx.AsyncClient,
        owns_http: bool,
    ) -> None:
        self.descriptor = descriptor
        self.info = info
        self._http = http
        self._owns_http = owns_http
        # Analysis and render run once per template and artifact. httpx opens a connection and runs a failing
        # `import sniffio` per request, which cost about a quarter of generation time on a large project, so these
        # two calls use one keep-alive aiohttp session instead.
        self._fast: aiohttp.ClientSession | None = None

    async def _post(self, path: str, content: str, operation: str) -> str:
        if self._fast is None:
            self._fast = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=request_timeout_seconds(), connect=10.0),
                connector=aiohttp.TCPConnector(limit=0),
                headers={"content-type": "application/json"},
            )
        async with self._fast.post(
            str(self.descriptor.url).rstrip("/") + path, data=content.encode("utf-8")
        ) as response:
            text = await response.text()
            _raise_for_aiohttp_status(response.status, text, operation)
            return text

    @classmethod
    async def connect(
        cls,
        descriptor_path: str | Path,
        *,
        descriptor: ServerDescriptor | None = None,
        http: httpx.AsyncClient | None = None,
    ) -> TemplateServerClient:
        source = Path(descriptor_path).resolve()
        resolved_descriptor = descriptor or _single_template_descriptor(source)
        owns_http = http is None
        client = http or httpx.AsyncClient(
            timeout=httpx.Timeout(request_timeout_seconds(), connect=10.0)
        )
        try:
            info = await discover_server(resolved_descriptor, http=client)
        except Exception:
            if owns_http:
                await client.aclose()
            raise

        return cls(resolved_descriptor, info, client, owns_http)

    async def open_session(self, client_id: str | None = None) -> TemplateSession:
        resolved_client_id = client_id or f"dryv-api-{uuid4().hex}"
        request = SessionOpenRequest(client_id=resolved_client_id)
        if self.info.session_url is None or self.info.websocket_url is None:
            raise TemplateServerRequestError("template server has no session address")
        response = await self._http.post(
            self.info.session_url,
            content=encode_session_open_request(request),
            headers=_JSON_HEADERS,
        )
        response.raise_for_status()
        opened = parse_session_open_response(response.json())

        session = TemplateSession(
            websocket_url=self.info.websocket_url,
            client_id=resolved_client_id,
            session_id=opened.session_id,
        )
        await session.connect()
        return session

    async def close(self) -> None:
        if self._fast is not None:
            await self._fast.close()
            self._fast = None
        if self._owns_http:
            await self._http.aclose()

    async def analyze(self, request: TemplateAnalysisRequest) -> TemplateAnalysisResult:
        text = await self._post("/analysis", request.model_dump_json(), "analysis")
        return TemplateAnalysisResult.model_validate_json(text)

    async def render_snapshot(self, request: TemplateRenderRequest) -> TemplateRenderResult:
        text = await self._post("/render", request.model_dump_json(), "render")
        return TemplateRenderResult.model_validate_json(text)

    async def __aenter__(self) -> TemplateServerClient:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.close()


def _single_template_descriptor(source: Path) -> ServerDescriptor:
    descriptors = tuple(
        descriptor
        for descriptor in load_server_descriptors(source)
        if descriptor.kind.name == "TEMPLATE_SERVER"
    )
    if len(descriptors) != 1:
        raise ValueError(
            f"{source} must contain exactly one TEMPLATE_SERVER entry for direct connection"
        )
    return descriptors[0]
