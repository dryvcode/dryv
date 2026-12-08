"""Typed persistent client-session and shared activity contracts."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

CLIENT_SESSION_PROTOCOL_VERSION = "dryv.client-session/v1alpha1"
CLIENT_HEARTBEAT_INTERVAL_SECONDS = 20
CLIENT_HEARTBEAT_TIMEOUT_SECONDS = 60


class ClientKind(StrEnum):
    CLI = "CLI"
    VSCODE = "VSCODE"
    WEB = "WEB"
    AGENT = "AGENT"
    OTHER = "OTHER"


class ActivityStreamKind(StrEnum):
    SYSTEM = "system"
    PROJECT = "project"
    BUILD = "build"


class ActivityEventKind(StrEnum):
    TEMPLATE_SERVER_CONNECTED = "templateServer.connected"
    TEMPLATE_SERVER_DISCONNECTED = "templateServer.disconnected"
    PREPARE_STARTED = "prepare.started"
    PREPARE_COMPLETED = "prepare.completed"
    PREPARE_FAILED = "prepare.failed"
    AUTHORING_STARTED = "authoring.started"
    AUTHORING_COMPLETED = "authoring.completed"
    AUTHORING_FAILED = "authoring.failed"
    VALIDATE_STARTED = "validate.started"
    VALIDATE_COMPLETED = "validate.completed"
    VALIDATE_FAILED = "validate.failed"
    PLAN_STARTED = "plan.started"
    PLAN_COMPLETED = "plan.completed"
    PLAN_FAILED = "plan.failed"
    GENERATION_STARTED = "generation.started"
    GENERATION_DIAGNOSTIC = "generation.diagnostic"
    GENERATION_COMPLETED = "generation.completed"
    GENERATION_FAILED = "generation.failed"
    BUILD_DISCARDED = "build.discarded"


def _require_text(value: str, field: str) -> None:
    if not value.strip():
        raise ValueError(f"{field} must not be empty")


@dataclass(frozen=True, slots=True)
class ActivityStreamRef:
    kind: ActivityStreamKind
    id: str | None = None

    def __post_init__(self) -> None:
        if self.kind is ActivityStreamKind.SYSTEM:
            if self.id is not None:
                raise ValueError("system activity stream must not have an id")
            return
        if self.id is None:
            raise ValueError(f"{self.kind.value} activity stream requires an id")
        _require_text(self.id, "activity stream id")


@dataclass(frozen=True, slots=True)
class ClientHello:
    client_id: str
    kind: ClientKind
    version: str
    protocol_version: str = CLIENT_SESSION_PROTOCOL_VERSION

    def __post_init__(self) -> None:
        _require_text(self.client_id, "client_id")
        _require_text(self.version, "version")
        if self.protocol_version != CLIENT_SESSION_PROTOCOL_VERSION:
            raise ValueError(
                f"unsupported client session protocol version: {self.protocol_version!r}"
            )


@dataclass(frozen=True, slots=True)
class ClientSessionOpened:
    session_id: str
    heartbeat_interval_seconds: int = CLIENT_HEARTBEAT_INTERVAL_SECONDS
    heartbeat_timeout_seconds: int = CLIENT_HEARTBEAT_TIMEOUT_SECONDS

    def __post_init__(self) -> None:
        _require_text(self.session_id, "session_id")
        if self.heartbeat_interval_seconds <= 0:
            raise ValueError("heartbeat_interval_seconds must be positive")
        if self.heartbeat_timeout_seconds <= self.heartbeat_interval_seconds:
            raise ValueError("heartbeat_timeout_seconds must exceed heartbeat interval")


@dataclass(frozen=True, slots=True)
class ClientHeartbeat:
    sequence: int

    def __post_init__(self) -> None:
        if self.sequence < 0:
            raise ValueError("heartbeat sequence must not be negative")


@dataclass(frozen=True, slots=True)
class ClientHeartbeatAck:
    sequence: int

    def __post_init__(self) -> None:
        if self.sequence < 0:
            raise ValueError("heartbeat sequence must not be negative")


@dataclass(frozen=True, slots=True)
class SubscriptionRequest:
    stream: ActivityStreamRef
    after_sequence: int | None = None

    def __post_init__(self) -> None:
        if self.after_sequence is not None and self.after_sequence < 0:
            raise ValueError("after_sequence must not be negative")


@dataclass(frozen=True, slots=True)
class SubscriptionOpened:
    subscription_id: str
    stream: ActivityStreamRef
    current_sequence: int
    replay_from: int | None = None
    replay_truncated: bool = False

    def __post_init__(self) -> None:
        _require_text(self.subscription_id, "subscription_id")
        if self.current_sequence < 0:
            raise ValueError("current_sequence must not be negative")
        if self.replay_from is not None and self.replay_from < 1:
            raise ValueError("replay_from must be positive when provided")


@dataclass(frozen=True, slots=True)
class SubscriptionClose:
    subscription_id: str

    def __post_init__(self) -> None:
        _require_text(self.subscription_id, "subscription_id")


@dataclass(frozen=True, slots=True)
class SubscriptionClosed:
    subscription_id: str

    def __post_init__(self) -> None:
        _require_text(self.subscription_id, "subscription_id")


@dataclass(frozen=True, slots=True)
class ActivityEvent:
    event_id: str
    stream: ActivityStreamRef
    sequence: int
    kind: ActivityEventKind
    request_id: str | None = None
    build_id: str | None = None
    project_session_id: str | None = None
    actor_client_session_id: str | None = None
    state: str | None = None
    message: str | None = None
    artifact_count: int | None = None
    record_count: int | None = None
    server_name: str | None = None
    server_url: str | None = None

    def __post_init__(self) -> None:
        _require_text(self.event_id, "event_id")
        if self.sequence < 1:
            raise ValueError("activity sequence must be positive")
        for field, value in (
            ("request_id", self.request_id),
            ("build_id", self.build_id),
            ("project_session_id", self.project_session_id),
            ("actor_client_session_id", self.actor_client_session_id),
            ("state", self.state),
            ("message", self.message),
            ("server_name", self.server_name),
            ("server_url", self.server_url),
        ):
            if value is not None:
                _require_text(value, field)
        if self.artifact_count is not None and self.artifact_count < 0:
            raise ValueError("artifact_count must not be negative")
        if self.record_count is not None and self.record_count < 0:
            raise ValueError("record_count must not be negative")
