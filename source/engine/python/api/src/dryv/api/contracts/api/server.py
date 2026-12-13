"""Typed client-facing Dryv API server contracts."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlparse

from dryv.engine.contracts.engine import EngineCapabilities

from dryv.api.contracts.plugins.templates import ServerKind

from .session import (
    CLIENT_HEARTBEAT_INTERVAL_SECONDS,
    CLIENT_HEARTBEAT_TIMEOUT_SECONDS,
    CLIENT_SESSION_PROTOCOL_VERSION,
    ActivityStreamKind,
)

API_PROTOCOL_VERSION = "dryv.api/v1alpha1"
API_SERVER_VERSION = "0.1.0"


class ApiServerKind(StrEnum):
    DRYV_API = "DRYV_API"


def _require_url(value: str, field: str, schemes: set[str]) -> None:
    if not value.strip():
        raise ValueError(f"{field} must not be empty")
    parsed = urlparse(value)
    if parsed.scheme not in schemes or not parsed.netloc:
        expected = ", ".join(sorted(schemes))
        raise ValueError(f"{field} must be an absolute URL using {expected}")


@dataclass(frozen=True, slots=True)
class ApiTemplateServerInfo:
    kind: ServerKind
    name: str
    version: str
    protocol_version: str
    ready: bool
    # All three are null for a server the Engine started itself and speaks to over stdio.
    url: str | None
    websocket_url: str | None
    session_url: str | None
    capabilities: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.kind is not ServerKind.TEMPLATE_SERVER:
            raise ValueError("template server kind must be TEMPLATE_SERVER")
        for field, value in (
            ("name", self.name),
            ("version", self.version),
            ("protocol_version", self.protocol_version),
        ):
            if not value.strip():
                raise ValueError(f"{field} must not be empty")
        if self.url is not None:
            _require_url(self.url, "url", {"http", "https"})
        if self.websocket_url is not None:
            _require_url(self.websocket_url, "websocket_url", {"ws", "wss"})
        if self.session_url is not None:
            _require_url(self.session_url, "session_url", {"http", "https"})
        for capability in self.capabilities:
            if not capability.strip():
                raise ValueError("template server capabilities must not contain empty values")


@dataclass(frozen=True, slots=True)
class ApiClientSessionInfo:
    protocol_version: str
    websocket_url: str
    heartbeat_interval_seconds: int = CLIENT_HEARTBEAT_INTERVAL_SECONDS
    heartbeat_timeout_seconds: int = CLIENT_HEARTBEAT_TIMEOUT_SECONDS
    streams: tuple[ActivityStreamKind, ...] = (
        ActivityStreamKind.SYSTEM,
        ActivityStreamKind.PROJECT,
        ActivityStreamKind.BUILD,
    )

    def __post_init__(self) -> None:
        if self.protocol_version != CLIENT_SESSION_PROTOCOL_VERSION:
            raise ValueError(
                f"unsupported client session protocol version: {self.protocol_version!r}"
            )
        _require_url(self.websocket_url, "websocket_url", {"ws", "wss"})
        if self.heartbeat_interval_seconds <= 0:
            raise ValueError("heartbeat_interval_seconds must be positive")
        if self.heartbeat_timeout_seconds <= self.heartbeat_interval_seconds:
            raise ValueError("heartbeat_timeout_seconds must exceed heartbeat interval")
        if not self.streams:
            raise ValueError("client session streams must not be empty")


@dataclass(frozen=True, slots=True)
class ApiServerInfo:
    kind: ApiServerKind
    name: str
    version: str
    protocol_version: str
    capabilities: tuple[str, ...]
    engine: EngineCapabilities
    url: str | None = None
    template_servers: tuple[ApiTemplateServerInfo, ...] = ()
    client_session: ApiClientSessionInfo | None = None
    max_request_body_bytes: int | None = None

    def __post_init__(self) -> None:
        if self.kind is not ApiServerKind.DRYV_API:
            raise ValueError("kind must be DRYV_API")
        if not self.name.strip():
            raise ValueError("name must not be empty")
        if not self.version.strip():
            raise ValueError("version must not be empty")
        if self.protocol_version != API_PROTOCOL_VERSION:
            raise ValueError(f"unsupported API protocol version: {self.protocol_version!r}")
        if self.url is not None:
            _require_url(self.url, "url", {"http", "https"})
        for capability in self.capabilities:
            if not capability.strip():
                raise ValueError("capabilities must not contain empty values")
        for server in self.template_servers:
            if not isinstance(server, ApiTemplateServerInfo):
                raise TypeError("template_servers must contain ApiTemplateServerInfo values")
        if self.client_session is not None and not isinstance(
            self.client_session, ApiClientSessionInfo
        ):
            raise TypeError("client_session must be ApiClientSessionInfo when provided")
        if self.max_request_body_bytes is not None and self.max_request_body_bytes <= 0:
            raise ValueError("max_request_body_bytes must be positive when provided")


@dataclass(frozen=True, slots=True)
class ApiError:
    code: str
    message: str
    request_id: str | None = None

    def __post_init__(self) -> None:
        if not self.code.strip():
            raise ValueError("code must not be empty")
        if not self.message.strip():
            raise ValueError("message must not be empty")
        if self.request_id is not None and not self.request_id.strip():
            raise ValueError("request_id must not be empty when provided")
