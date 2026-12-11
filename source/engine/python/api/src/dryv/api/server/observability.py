"""Human-readable observability for the Dryv API process."""

from __future__ import annotations

import json
import logging
import os
import sys
from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime
from time import perf_counter
from typing import Final
from uuid import uuid4

from aiohttp import web

from dryv.api.server.request_keys import TRACE_KEY

_LOGGER_NAME: Final = "dryv.api"
_RESET: Final = "\x1b[0m"
_DIM: Final = "\x1b[2m"
_BOLD: Final = "\x1b[1m"
_GREEN: Final = "\x1b[32m"
_YELLOW: Final = "\x1b[33m"
_RED: Final = "\x1b[31m"
_BLUE: Final = "\x1b[34m"
_CYAN: Final = "\x1b[36m"
_MAGENTA: Final = "\x1b[35m"

_SCOPE_COLORS: Final[dict[str, str]] = {
    "HTTP": _CYAN,
    "HttpLoggerMiddleware": _CYAN,
    "Authoring": _MAGENTA,
    "Bootstrap": _GREEN,
    "Router": _BLUE,
    "Engine": _BLUE,
    "Renderer": _MAGENTA,
    "Generate": _BLUE,
    "WebSocket": _MAGENTA,
    "Client": _CYAN,
}

logger = logging.getLogger(_LOGGER_NAME)
_debug_enabled = False

RequestHandler = Callable[[web.Request], Awaitable[web.StreamResponse]]
LogDetails = Sequence[tuple[str, object]]


def _compact_detail(label: str, value: object) -> str:
    text = str(value)
    if _debug_enabled:
        return text

    if label == "session" and text.startswith("client-session-") and len(text) > 23:
        return f"client-session-{text[15:23]}"

    if label in {"session", "build"}:
        prefix = f"{label}-"
        if text.startswith(prefix) and len(text) > len(prefix) + 8:
            return f"{prefix}{text[len(prefix) : len(prefix) + 8]}"
        if len(text) > 16:
            return f"{text[:12]}…"

    if label in {"req", "request"} and len(text) > 16:
        return f"{text[:12]}…"

    if label == "digest" and text.startswith("sha256:") and len(text) > 20:
        return f"{text[:19]}…"

    return text


class DryvConsoleFormatter(logging.Formatter):
    """Readable terminal formatter with Nest-like single-line events."""

    def __init__(self, *, color: bool) -> None:
        super().__init__()
        self._color = color

    def _paint(self, value: str, color: str) -> str:
        if not self._color:
            return value
        return f"{color}{value}{_RESET}"

    def _prefix(self, record: logging.LogRecord) -> tuple[str, str]:
        timestamp = datetime.fromtimestamp(record.created).strftime("%m/%d/%Y, %I:%M:%S %p")
        scope = str(getattr(record, "scope", "API"))
        level = "LOG" if record.levelno == logging.INFO else record.levelname
        level_color = {
            logging.DEBUG: _MAGENTA,
            logging.INFO: _GREEN,
            logging.WARNING: _YELLOW,
            logging.ERROR: _RED,
            logging.CRITICAL: _RED,
        }.get(record.levelno, _GREEN)
        scope_color = _SCOPE_COLORS.get(scope, _CYAN)

        pid = str(os.getpid())
        plain = f"[Dryv] {pid}  - {timestamp}     {level:<5} [{scope}]"
        painted = (
            f"{self._paint('[Dryv]', _CYAN)} "
            f"{self._paint(f'{pid}  - {timestamp}', _DIM)}     "
            f"{self._paint(f'{level:<5}', level_color)} "
            f"{self._paint(f'[{scope}]', scope_color)}"
        )
        return plain, painted

    def _http_message(self, record: logging.LogRecord) -> str:
        method = str(getattr(record, "http_method", ""))
        path = str(getattr(record, "http_path", ""))
        status = int(getattr(record, "http_status", 0))
        duration_ms = float(getattr(record, "duration_ms", 0.0))
        request_id = str(getattr(record, "request_id", ""))
        direction = str(getattr(record, "http_direction", "response"))

        if direction == "request":
            return f"[{request_id}] {method} {path}"

        status_color = _RED if status >= 500 else _YELLOW if status >= 400 else _GREEN
        marker = "✖" if status >= 500 else "!" if status >= 400 else "✓"
        duration = f"{duration_ms:.0f}ms" if duration_ms >= 10 else f"{duration_ms:.1f}ms"

        return (
            f"[{request_id}] "
            f"{self._paint('-->', _DIM)} "
            f"{self._paint(marker, status_color)} "
            f"{self._paint(str(status), status_color)} · {duration}"
        )

    def _details(self, record: logging.LogRecord) -> list[str]:
        raw_details = getattr(record, "details", ())
        details: list[tuple[str, object]] = []
        if isinstance(raw_details, (list, tuple)):
            for item in raw_details:
                if isinstance(item, tuple) and len(item) == 2 and isinstance(item[0], str):
                    details.append((item[0], item[1]))

        if not details:
            return []

        rendered: list[str] = []
        for label, value in details:
            rendered.append(
                f"{self._paint(label, _CYAN)} {self._paint(_compact_detail(label, value), _DIM)}"
            )
        return rendered

    def format(self, record: logging.LogRecord) -> str:
        _plain_prefix, painted_prefix = self._prefix(record)
        event_kind = str(getattr(record, "event_kind", "message"))
        if event_kind == "http":
            message = self._http_message(record)
        else:
            message = self._paint(record.getMessage(), _BOLD)

        lines = [f"{painted_prefix} {message}"]
        lines.extend(f"{painted_prefix} {detail}" for detail in self._details(record))
        rendered = "\n".join(lines)
        if record.exc_info:
            rendered = f"{rendered}\n{self.formatException(record.exc_info)}"
        return rendered


def configure_logging(*, debug: bool = False, color: bool | None = None) -> None:
    """Configure only Dryv API logging; do not take over the process root logger."""

    global _debug_enabled
    _debug_enabled = debug
    use_color = sys.stderr.isatty() and "NO_COLOR" not in os.environ if color is None else color

    handler = logging.StreamHandler()
    handler.setFormatter(DryvConsoleFormatter(color=use_color))

    logger.handlers.clear()
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG if debug else logging.INFO)
    logger.propagate = False


def debug_enabled() -> bool:
    return _debug_enabled


def log(
    level: int,
    scope: str,
    message: str,
    *args: object,
    exc_info: bool = False,
    details: LogDetails = (),
) -> None:
    """Emit one Dryv API event with optional inline metadata."""

    logger.log(
        level,
        message,
        *args,
        extra={"scope": scope, "details": tuple(details)},
        exc_info=True if exc_info else None,
    )


def route_descriptions(app: web.Application) -> tuple[tuple[str, str, str], ...]:
    """Return stable method/path/transport descriptions for the startup route table."""

    descriptions: list[tuple[str, str, str]] = []
    seen: set[tuple[str, str]] = set()
    websocket_handlers = {
        "client_session",
        "generate",
        "generate_authored_build",
        "ingest_authoring",
    }

    for route in app.router.routes():
        method = route.method
        if method == "HEAD":
            continue
        canonical = getattr(route.resource, "canonical", None)
        if not isinstance(canonical, str):
            continue
        key = (method, canonical)
        if key in seen:
            continue
        seen.add(key)
        handler_name = getattr(route.handler, "__name__", "")
        transport = "WebSocket" if handler_name in websocket_handlers else "HTTP"
        descriptions.append(("WS" if transport == "WebSocket" else method, canonical, transport))
    return tuple(descriptions)


def log_routes(app: web.Application) -> None:
    for method, path, transport in route_descriptions(app):
        suffix = " websocket" if transport == "WebSocket" else " route"
        log(logging.INFO, "RouterExplorer", "Mapped {%s, %s}%s +0ms", path, method, suffix)


def _find_error_detail(value: object) -> str | None:
    if isinstance(value, dict):
        code = value.get("code")
        message = value.get("message")
        if isinstance(code, str) and isinstance(message, str):
            return f"{code}: {message}"
        for nested in value.values():
            detail = _find_error_detail(nested)
            if detail is not None:
                return detail
    if isinstance(value, list):
        for nested in value:
            detail = _find_error_detail(nested)
            if detail is not None:
                return detail
    return None


def _response_error_detail(response: web.StreamResponse) -> str | None:
    if not isinstance(response, web.Response) or response.status < 400:
        return None
    text = response.text
    if not text:
        return None
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        compact = " ".join(text.split())
        return compact[:300] if compact else None
    return _find_error_detail(payload)


def _matched_route(request: web.Request) -> str:
    route = request.match_info.route
    resource = getattr(route, "resource", None)
    canonical = getattr(resource, "canonical", None)
    return canonical if isinstance(canonical, str) else "unmatched"


def _display_path(request: web.Request) -> str:
    matched = _matched_route(request)
    if matched != "unmatched":
        return matched
    return request.path_qs


def _request_details(
    request: web.Request,
    *,
    error: str | None = None,
) -> tuple[tuple[str, object], ...]:
    details: list[tuple[str, object]] = []
    session_id = request.match_info.get("session_id")
    build_id = request.match_info.get("build_id")
    if session_id:
        details.append(("session", session_id))
    if build_id:
        details.append(("build", build_id))
    if debug_enabled() and request.query_string:
        details.append(("query", request.query_string))
    if error:
        details.append(("error", error))
    return tuple(details)


def _log_http_request(request: web.Request, *, request_id: str) -> None:
    logger.log(
        logging.INFO,
        "",
        extra={
            "scope": "HttpLoggerMiddleware",
            "event_kind": "http",
            "http_direction": "request",
            "http_method": request.method,
            "http_path": _display_path(request),
            "http_status": 0,
            "duration_ms": 0.0,
            "request_id": request_id,
            "details": _request_details(request),
        },
    )


def _log_http_response(
    request: web.Request,
    *,
    status: int,
    duration_ms: float,
    request_id: str,
    error: str | None = None,
    exc_info: bool = False,
) -> None:
    level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
    logger.log(
        level,
        "",
        extra={
            "scope": "HttpLoggerMiddleware",
            "event_kind": "http",
            "http_direction": "response",
            "http_method": request.method,
            "http_path": _display_path(request),
            "http_status": status,
            "duration_ms": duration_ms,
            "request_id": request_id,
            "details": _request_details(request, error=error),
        },
        exc_info=True if exc_info else None,
    )


@web.middleware
async def request_logging_middleware(
    request: web.Request,
    handler: RequestHandler,
) -> web.StreamResponse:
    """Log every API request with status and duration while preserving aiohttp behavior."""

    trace = request.get(TRACE_KEY)
    request_id = trace.request_id if trace is not None else uuid4().hex[:12]
    started = perf_counter()
    _log_http_request(request, request_id=request_id)

    if debug_enabled():
        log(
            logging.DEBUG,
            "HTTP",
            "Request started: %s %s",
            request.method,
            _display_path(request),
            details=(
                ("route", _matched_route(request)),
                ("peer", request.remote or "unknown"),
                ("req", request_id),
            ),
        )

    try:
        response = await handler(request)
    except web.HTTPException as exc:
        duration_ms = (perf_counter() - started) * 1000
        _log_http_response(
            request,
            status=exc.status,
            duration_ms=duration_ms,
            request_id=request_id,
            error=exc.reason,
        )
        raise
    except Exception as exc:
        duration_ms = (perf_counter() - started) * 1000
        message = str(exc).strip() or type(exc).__name__
        _log_http_response(
            request,
            status=500,
            duration_ms=duration_ms,
            request_id=request_id,
            error=message,
            exc_info=debug_enabled(),
        )
        raise

    duration_ms = (perf_counter() - started) * 1000
    _log_http_response(
        request,
        status=response.status,
        duration_ms=duration_ms,
        request_id=request_id,
        error=_response_error_detail(response),
    )
    return response
