"""Bootstrap and runtime discovery contracts for template servers."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlparse

SERVER_API_VERSION = "dryv.server/v1alpha1"
TEMPLATE_PROTOCOL_VERSION = "dryv.templates/v1alpha1"


class RuntimeKind(StrEnum):
    """A language runtime the Engine finds on the machine to start a template server."""

    JAVASCRIPT = "javascript"
    PYTHON = "python"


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
    """How to reach one template server: exactly one of `url`, `runtime` or `command`.

    `url` is a server somebody else runs, reached over HTTP. The other two are started by the Engine and
    spoken to over standard input and output: `runtime` with the JavaScript file (`entry`) or Python module
    (`module`) to run on it, or a full `command` for any other language.
    """

    api_version: str
    kind: ServerKind
    name: str
    url: str | None = None
    runtime: RuntimeKind | None = None
    entry: str | None = None
    module: str | None = None
    command: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        if self.api_version != SERVER_API_VERSION:
            raise ValueError(f"unsupported server apiVersion: {self.api_version!r}")
        _require_text(self.name, "name")
        if self.url is not None:
            _require_url(self.url, "url", {"http", "https"})
        if self.kind is not ServerKind.TEMPLATE_SERVER:
            if self.url is None or (self.runtime, self.command) != (None, None):
                raise ValueError(f"{self.kind.value} is reached by url only")
            return
        if sum(source is not None for source in (self.url, self.runtime, self.command)) != 1:
            raise ValueError("declare exactly one of url, runtime or command")
        if self.command is not None:
            if not self.command:
                raise ValueError("command must contain at least one item")
            for item in self.command:
                _require_text(item, "command item")
        needed = {
            RuntimeKind.JAVASCRIPT: ("entry", self.entry),
            RuntimeKind.PYTHON: ("module", self.module),
        }
        for runtime, (field, value) in needed.items():
            if runtime is self.runtime:
                _require_text(value or "", field)
            elif value is not None:
                raise ValueError(f"{field} is only valid with runtime: {runtime.value}")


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
    # Null for a server the Engine started itself: it has no address.
    websocket_url: str | None
    session_url: str | None
    capabilities: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.kind is not ServerKind.TEMPLATE_SERVER:
            raise ValueError("runtime server kind must be TEMPLATE_SERVER")
        _require_text(self.name, "name")
        _require_text(self.version, "version")
        _require_text(self.protocol_version, "protocol_version")
        if self.websocket_url is not None:
            _require_url(self.websocket_url, "websocket_url", {"ws", "wss"})
        if self.session_url is not None:
            _require_url(self.session_url, "session_url", {"http", "https"})
        for capability in self.capabilities:
            _require_text(capability, "capability")
