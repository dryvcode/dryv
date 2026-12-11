"""Parse and encode the persistent Dryv client-session protocol."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TypeAlias

from dryv.api.contracts.api import (
    CLIENT_SESSION_PROTOCOL_VERSION,
    ActivityEvent,
    ActivityStreamKind,
    ActivityStreamRef,
    ClientHeartbeat,
    ClientHeartbeatAck,
    ClientHello,
    ClientKind,
    ClientSessionOpened,
    SubscriptionClose,
    SubscriptionClosed,
    SubscriptionOpened,
    SubscriptionRequest,
)


@dataclass(frozen=True, slots=True)
class ClientSessionError:
    code: str
    message: str

    def __post_init__(self) -> None:
        if not self.code.strip() or not self.message.strip():
            raise ValueError("client session error code/message must not be empty")


ClientSessionInbound: TypeAlias = (
    ClientHello | ClientHeartbeat | SubscriptionRequest | SubscriptionClose
)


def _object(value: object, field: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be an object")
    for key in value:
        if not isinstance(key, str):
            raise ValueError(f"{field} keys must be strings")
    return value


def _reject_unknown(value: dict[str, object], allowed: set[str], field: str) -> None:
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ValueError(f"{field} contains unsupported fields: {', '.join(unknown)}")


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _integer(value: object, field: str, *, minimum: int = 0) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ValueError(f"{field} must be an integer >= {minimum}")
    return value


def _stream(value: object) -> ActivityStreamRef:
    data = _object(value, "stream")
    _reject_unknown(data, {"kind", "id"}, "stream")
    try:
        kind = ActivityStreamKind(_text(data.get("kind"), "stream.kind"))
    except ValueError as exc:
        raise ValueError("stream.kind must be system, project, or build") from exc
    raw_id = data.get("id")
    stream_id = None if raw_id is None else _text(raw_id, "stream.id")
    return ActivityStreamRef(kind=kind, id=stream_id)


def parse_client_session_message_text(raw: str) -> ClientSessionInbound:
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"client session message must be valid JSON: {exc.msg}") from exc
    data = _object(parsed, "client session message")
    message_type = _text(data.get("type"), "type")

    if message_type == "client.hello":
        _reject_unknown(
            data,
            {"type", "protocolVersion", "clientId", "kind", "version"},
            message_type,
        )
        protocol_version = _text(data.get("protocolVersion"), "protocolVersion")
        if protocol_version != CLIENT_SESSION_PROTOCOL_VERSION:
            raise ValueError(f"unsupported client session protocol version: {protocol_version!r}")
        try:
            kind = ClientKind(_text(data.get("kind"), "kind"))
        except ValueError as exc:
            raise ValueError("kind must be CLI, VSCODE, WEB, AGENT, or OTHER") from exc
        return ClientHello(
            client_id=_text(data.get("clientId"), "clientId"),
            kind=kind,
            version=_text(data.get("version"), "version"),
            protocol_version=protocol_version,
        )

    if message_type == "session.heartbeat":
        _reject_unknown(data, {"type", "sequence"}, message_type)
        return ClientHeartbeat(sequence=_integer(data.get("sequence"), "sequence"))

    if message_type == "session.subscribe":
        _reject_unknown(data, {"type", "stream", "after"}, message_type)
        raw_after = data.get("after")
        after = None if raw_after is None else _integer(raw_after, "after")
        return SubscriptionRequest(stream=_stream(data.get("stream")), after_sequence=after)

    if message_type == "session.unsubscribe":
        _reject_unknown(data, {"type", "subscriptionId"}, message_type)
        return SubscriptionClose(
            subscription_id=_text(data.get("subscriptionId"), "subscriptionId")
        )

    raise ValueError(f"unsupported client session message type {message_type!r}")


def _stream_wire(stream: ActivityStreamRef) -> dict[str, object]:
    return {"kind": stream.kind.value, "id": stream.id}


def encode_session_opened(opened: ClientSessionOpened) -> str:
    return json.dumps(
        {
            "type": "session.opened",
            "protocolVersion": CLIENT_SESSION_PROTOCOL_VERSION,
            "sessionId": opened.session_id,
            "heartbeat": {
                "intervalSeconds": opened.heartbeat_interval_seconds,
                "timeoutSeconds": opened.heartbeat_timeout_seconds,
            },
        },
        separators=(",", ":"),
    )


def encode_heartbeat_ack(ack: ClientHeartbeatAck) -> str:
    return json.dumps(
        {"type": "session.heartbeat.ack", "sequence": ack.sequence},
        separators=(",", ":"),
    )


def encode_subscription_opened(opened: SubscriptionOpened) -> str:
    return json.dumps(
        {
            "type": "subscription.opened",
            "subscriptionId": opened.subscription_id,
            "stream": _stream_wire(opened.stream),
            "currentSequence": opened.current_sequence,
            "replayFrom": opened.replay_from,
            "replayTruncated": opened.replay_truncated,
        },
        separators=(",", ":"),
    )


def encode_subscription_closed(closed: SubscriptionClosed) -> str:
    return json.dumps(
        {"type": "subscription.closed", "subscriptionId": closed.subscription_id},
        separators=(",", ":"),
    )


def encode_activity_event(event: ActivityEvent) -> str:
    return json.dumps(
        {
            "type": "activity.event",
            "eventId": event.event_id,
            "stream": _stream_wire(event.stream),
            "sequence": event.sequence,
            "kind": event.kind.value,
            "requestId": event.request_id,
            "buildId": event.build_id,
            "projectSessionId": event.project_session_id,
            "actorClientSessionId": event.actor_client_session_id,
            "state": event.state,
            "message": event.message,
            "artifactCount": event.artifact_count,
            "recordCount": event.record_count,
            "serverName": event.server_name,
            "serverUrl": event.server_url,
        },
        separators=(",", ":"),
    )


def encode_session_error(error: ClientSessionError) -> str:
    return json.dumps(
        {"type": "session.error", "code": error.code, "message": error.message},
        separators=(",", ":"),
    )
