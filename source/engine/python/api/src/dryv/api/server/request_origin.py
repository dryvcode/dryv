"""Refuse requests that a browser could send to a local Engine from another site.

A local Engine listens on loopback without authentication. Two checks keep web pages
from using it:

* Host: only loopback names (``localhost``, ``*.localhost``, ``127.0.0.0/8``, ``::1``)
  and hosts listed in ``DRYV_API_ALLOWED_HOSTS`` are served. This blocks DNS rebinding,
  where an attacker's hostname is made to resolve to 127.0.0.1.
* Origin: requests without an ``Origin`` header (the CLI, the VS Code extension host,
  server-to-server calls) are allowed. Browser requests must come from a loopback page,
  an allowed host, or a local app shell (VS Code webviews, Tauri); any other site is
  refused, on plain HTTP and on WebSocket upgrades alike.
"""

from __future__ import annotations

import ipaddress
import os
from collections.abc import Awaitable, Callable, Iterable
from urllib.parse import urlsplit

from aiohttp import web
from aiohttp.typedefs import Middleware

ALLOWED_HOSTS_ENV = "DRYV_API_ALLOWED_HOSTS"

# Schemes of local application shells that embed a web view.
_LOCAL_APP_SCHEMES = frozenset({"vscode-webview", "vscode-file", "tauri"})

Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]


def allowed_hosts_from_env(environ: dict[str, str] | None = None) -> tuple[str, ...]:
    """Read ``DRYV_API_ALLOWED_HOSTS``: comma or space separated host names."""

    source = os.environ if environ is None else environ
    raw = source.get(ALLOWED_HOSTS_ENV, "")
    return tuple(item.strip().lower() for item in raw.replace(",", " ").split() if item.strip())


def _hostname(value: str) -> str | None:
    """The host name of a ``Host`` header value, without port or IPv6 brackets."""

    value = value.strip().lower()
    if not value:
        return None
    if value.startswith("["):
        end = value.find("]")
        return value[1:end] if end > 0 else None
    if value.count(":") > 1:
        return value  # a bare IPv6 address
    return value.split(":", 1)[0]


def is_loopback_host(host: str) -> bool:
    host = host.rstrip(".")
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class RequestOriginPolicy:
    def __init__(self, allowed_hosts: Iterable[str] = ()) -> None:
        self._allowed = frozenset(
            host.strip().lower().rstrip(".") for host in allowed_hosts if host.strip()
        )

    def host_allowed(self, host_header: str | None) -> bool:
        if host_header is None:
            # HTTP/1.0 clients without a Host header are not browsers.
            return True
        host = _hostname(host_header)
        if host is None:
            return False
        return is_loopback_host(host) or host.rstrip(".") in self._allowed

    def origin_allowed(self, origin: str | None) -> bool:
        if origin is None:
            return True
        parts = urlsplit(origin.strip())
        scheme = parts.scheme.lower()
        if scheme in _LOCAL_APP_SCHEMES:
            return True
        if scheme not in {"http", "https"} or not parts.hostname:
            # Includes the opaque "null" origin of sandboxed frames and file pages.
            return False
        host = parts.hostname.lower()
        return is_loopback_host(host) or host.rstrip(".") in self._allowed


def request_origin_middleware(policy: RequestOriginPolicy) -> Middleware:
    @web.middleware
    async def middleware(request: web.Request, handler: Handler) -> web.StreamResponse:
        if not policy.host_allowed(request.headers.get("Host")):
            return web.json_response(
                {
                    "error": "host_not_allowed",
                    "message": f"Host is not allowed; set {ALLOWED_HOSTS_ENV}",
                },
                status=421,
            )
        if not policy.origin_allowed(request.headers.get("Origin")):
            return web.json_response(
                {"error": "origin_not_allowed", "message": "Cross-site requests are not allowed"},
                status=403,
            )
        return await handler(request)

    return middleware
