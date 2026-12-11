"""Bootstrap and runtime discovery contracts for template servers."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlparse

SERVER_API_VERSION = "dryv.server/v1alpha1"
TEMPLATE_PROTOCOL_VERSION = "dryv.templates/v1alpha1"


class ServerKind(StrEnum):
    DRYV_API_SERVER = "DRYV_API_SERVER"
    TEMPLATE_SERVER = "TEMPLATE_SERVER"


def _require_text(value: str, field: str) -> None:
    if not value.strip():
        raise ValueError(f"{field} must not be empty")


def _require_url(value: str, field: str, schemes: set[str]) -> None:
    _require_text(value, field)
    parsed = urlparse(value)
    if parsed.scheme not in schemes or not parsed.netloc:
        expected = ", ".join(sorted(schemes))
        raise ValueError(f"{field} must be an absolute URL using {expected}")


@dataclass(frozen=True, slots=True)
class ServerDescriptor:
    api_version: str
    kind: ServerKind
    name: str
    url: str
    command: tuple[str, ...] | None = None
    stdio_command: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        if self.api_version != SERVER_API_VERSION:
            raise ValueError(f"unsupported server apiVersion: {self.api_version!r}")
        _require_text(self.name, "name")
        _require_url(self.url, "url", {"http", "https"})
        if self.command is not None:
            if self.kind is not ServerKind.TEMPLATE_SERVER:
                raise ValueError("command is only valid for TEMPLATE_SERVER")
            if not self.command:
                raise ValueError("command must contain at least one item")
            for item in self.command:
                _require_text(item, "command item")
        if self.stdio_command is not None:
            if self.kind is not ServerKind.TEMPLATE_SERVER:
                raise ValueError("stdio_command is only valid for TEMPLATE_SERVER")
            if not self.stdio_command:
                raise ValueError("stdio_command must contain at least one item")
            for item in self.stdio_command:
                _require_text(item, "stdio_command item")


@dataclass(frozen=True, slots=True)
class ServerRegistry:
    api_version: str
    servers: tuple[ServerDescriptor, ...]

    def __post_init__(self) -> None:
        if self.api_version != SERVER_API_VERSION:
            raise ValueError(f"unsupported server apiVersion: {self.api_version!r}")
        if not self.servers:
            raise ValueError("servers must contain at least one item")


@dataclass(frozen=True, slots=True)
class ServerInfo:
    kind: ServerKind
    name: str
    version: str
    protocol_version: str
    ready: bool
    websocket_url: str
    session_url: str
    capabilities: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.kind is not ServerKind.TEMPLATE_SERVER:
            raise ValueError("runtime server kind must be TEMPLATE_SERVER")
        _require_text(self.name, "name")
        _require_text(self.version, "version")
        _require_text(self.protocol_version, "protocol_version")
        _require_url(self.websocket_url, "websocket_url", {"ws", "wss"})
        _require_url(self.session_url, "session_url", {"http", "https"})
        for capability in self.capabilities:
            _require_text(capability, "capability")
