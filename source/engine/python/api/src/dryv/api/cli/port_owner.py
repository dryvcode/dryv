"""Tell who holds a port the Engine could not bind, so the error can say what to do."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Literal

PortOwner = Literal["dryv-api", "other"]


def port_owner(host: str, port: int, *, timeout: float = 1.0) -> PortOwner:
    """`dryv-api` when the address answers like a Dryv API (`/health`), otherwise `other`."""
    shown = "127.0.0.1" if host in ("0.0.0.0", "") else host
    try:
        with urllib.request.urlopen(f"http://{shown}:{port}/health", timeout=timeout) as response:
            body = json.loads(response.read(4096).decode("utf-8", "replace"))
    except (urllib.error.URLError, OSError, ValueError, TimeoutError):
        return "other"
    return "dryv-api" if isinstance(body, dict) and body.get("service") == "dryv-api" else "other"


def address_in_use_message(host: str, port: int, url: str) -> str:
    if port_owner(host, port) == "dryv-api":
        return (
            f"A Dryv API is already running at {url}. Use it, stop it, or start this one on "
            "another --port."
        )
    return (
        f"Port {port} at {url} is used by another service, not by a Dryv API. "
        "Choose another port with --port and point the client at it."
    )
