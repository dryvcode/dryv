"""Request tracing and usage logging.

Every request gets a W3C trace context (an incoming `traceparent` is continued, otherwise a new
trace starts), an `X-Request-Id`, and one request record. Code can add child spans with
`span(...)`. Records go to a `UsageRecorder` (no-op by default, in-memory for tests); recording
never blocks or fails a request. Hosted, account-associated metering belongs to the Dryv Platform.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from time import perf_counter
from typing import Any, Protocol

from aiohttp import web
from aiohttp.typedefs import Handler, Middleware

from dryv.api.server.request_keys import TRACE_KEY, TraceContext

_TRACEPARENT = re.compile(r"^00-([0-9a-f]{32})-([0-9a-f]{16})-[0-9a-f]{2}$")


def new_context(traceparent: str | None) -> TraceContext:
    """Continue the caller's trace when `traceparent` is valid, otherwise start one."""
    match = _TRACEPARENT.match(traceparent or "")
    trace_id = match.group(1) if match else secrets.token_hex(16)
    parent = match.group(2) if match else None
    if set(trace_id) == {"0"}:
        trace_id, parent = secrets.token_hex(16), None
    return TraceContext(trace_id, secrets.token_hex(8), parent, secrets.token_hex(6))


@dataclass(frozen=True, slots=True)
class RequestRecord:
    context: TraceContext
    method: str
    route: str
    status: int
    duration_ms: float
    request_bytes: int
    user_agent: str | None
    started_at: datetime
    error: str | None


@dataclass(frozen=True, slots=True)
class SpanRecord:
    trace_id: str
    span_id: str
    parent_span_id: str | None
    name: str
    status: str
    duration_ms: float
    attributes: dict[str, Any]
    started_at: datetime


class UsageRecorder(Protocol):
    def request(self, record: RequestRecord) -> None: ...
    def span(self, record: SpanRecord) -> None: ...
    def close(self) -> None: ...


@dataclass
class MemoryUsageRecorder:
    """Keeps records in memory: for tests and for running without a database."""

    requests: list[RequestRecord] = field(default_factory=list)
    spans: list[SpanRecord] = field(default_factory=list)

    def request(self, record: RequestRecord) -> None:
        self.requests.append(record)

    def span(self, record: SpanRecord) -> None:
        self.spans.append(record)

    def close(self) -> None:
        return None


class NullUsageRecorder:
    """Discards everything. The default when no database is configured."""

    def request(self, record: RequestRecord) -> None:
        return None

    def span(self, record: SpanRecord) -> None:
        return None

    def close(self) -> None:
        return None


def _route(request: web.Request) -> str:
    resource = request.match_info.route.resource
    return resource.canonical if resource is not None else request.path


def tracing_middleware(recorder: UsageRecorder) -> Middleware:
    @web.middleware
    async def trace_request(request: web.Request, handler: Handler) -> web.StreamResponse:
        context = new_context(request.headers.get("traceparent"))
        request[TRACE_KEY] = context
        started_at = datetime.now(UTC)
        began = perf_counter()
        status, error = 500, None
        try:
            response = await handler(request)
            status = response.status
            if not response.prepared:
                response.headers["traceparent"] = context.traceparent
                response.headers["X-Request-Id"] = context.request_id
            return response
        except web.HTTPException as exc:
            status, error = exc.status, exc.reason
            exc.headers["traceparent"] = context.traceparent
            exc.headers["X-Request-Id"] = context.request_id
            raise
        except Exception as exc:
            error = type(exc).__name__
            raise
        finally:
            recorder.request(
                RequestRecord(
                    context=context,
                    method=request.method,
                    route=_route(request),
                    status=status,
                    duration_ms=(perf_counter() - began) * 1000,
                    request_bytes=request.content_length or 0,
                    user_agent=(request.headers.get("User-Agent") or "")[:200] or None,
                    started_at=started_at,
                    error=error,
                )
            )

    return trace_request


@asynccontextmanager
async def span(
    request: web.Request, recorder: UsageRecorder, name: str, **attributes: Any
) -> AsyncIterator[None]:
    """Time a unit of work as a child span of the current request."""
    parent: TraceContext | None = request.get(TRACE_KEY)
    if parent is None:
        yield
        return
    started_at = datetime.now(UTC)
    began = perf_counter()
    status = "ok"
    try:
        yield
    except BaseException:
        status = "error"
        raise
    finally:
        recorder.span(
            SpanRecord(
                trace_id=parent.trace_id,
                span_id=secrets.token_hex(8),
                parent_span_id=parent.span_id,
                name=name,
                status=status,
                duration_ms=(perf_counter() - began) * 1000,
                attributes=attributes,
                started_at=started_at,
            )
        )
