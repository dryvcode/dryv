"""Bounded in-process client sessions and shared activity subscriptions."""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field
from time import monotonic
from uuid import uuid4

from dryv.api.contracts.api.session import (
    ActivityEvent,
    ActivityEventKind,
    ActivityStreamRef,
    ClientHeartbeatAck,
    ClientHello,
    ClientSessionOpened,
    SubscriptionClose,
    SubscriptionClosed,
    SubscriptionOpened,
    SubscriptionRequest,
)


class ClientSessionNotFoundError(RuntimeError):
    pass


class SlowClientSessionError(RuntimeError):
    pass


@dataclass(slots=True)
class _StreamState:
    sequence: int = 0
    events: deque[ActivityEvent] = field(default_factory=deque)


@dataclass(slots=True)
class _ClientState:
    hello: ClientHello
    opened: ClientSessionOpened
    queue: asyncio.Queue[ActivityEvent]
    subscriptions: dict[tuple[str, str | None], str] = field(default_factory=dict)
    subscription_streams: dict[str, tuple[str, str | None]] = field(default_factory=dict)
    last_seen: float = field(default_factory=monotonic)
    overrun: bool = False


class ActivityHub:
    """Operational activity hub shared by all API transports.

    Streams are independent from client connections. Many client sessions may subscribe to
    the same project/build stream and receive the same events. Event history is intentionally
    bounded and is not a canonical persistence layer.
    """

    def __init__(
        self,
        *,
        max_events_per_stream: int = 256,
        max_pending_events_per_client: int = 256,
    ) -> None:
        if max_events_per_stream <= 0:
            raise ValueError("max_events_per_stream must be positive")
        if max_pending_events_per_client <= 0:
            raise ValueError("max_pending_events_per_client must be positive")
        self._max_events_per_stream = max_events_per_stream
        self._max_pending_events_per_client = max_pending_events_per_client
        self._streams: dict[tuple[str, str | None], _StreamState] = {}
        self._clients: dict[str, _ClientState] = {}

    @staticmethod
    def _stream_key(stream: ActivityStreamRef) -> tuple[str, str | None]:
        return (stream.kind.value, stream.id)

    @property
    def connected_client_count(self) -> int:
        return len(self._clients)

    def is_connected(self, session_id: str) -> bool:
        return session_id in self._clients

    def open_client(self, hello: ClientHello) -> ClientSessionOpened:
        session_id = f"client-session-{uuid4()}"
        opened = ClientSessionOpened(session_id=session_id)
        self._clients[session_id] = _ClientState(
            hello=hello,
            opened=opened,
            queue=asyncio.Queue(maxsize=self._max_pending_events_per_client),
        )
        return opened

    def close_client(self, session_id: str) -> None:
        self._clients.pop(session_id, None)

    def heartbeat(self, session_id: str, sequence: int) -> ClientHeartbeatAck:
        client = self._client(session_id)
        client.last_seen = monotonic()
        return ClientHeartbeatAck(sequence=sequence)

    def touch(self, session_id: str) -> None:
        self._client(session_id).last_seen = monotonic()

    def subscribe(
        self,
        session_id: str,
        request: SubscriptionRequest,
    ) -> tuple[SubscriptionOpened, tuple[ActivityEvent, ...]]:
        client = self._client(session_id)
        key = self._stream_key(request.stream)
        stream_state = self._streams.setdefault(key, _StreamState())

        replay: tuple[ActivityEvent, ...] = ()
        replay_from: int | None = None
        replay_truncated = False
        if request.after_sequence is not None:
            if request.after_sequence > stream_state.sequence:
                raise ValueError(
                    f"after_sequence {request.after_sequence} exceeds current stream sequence "
                    f"{stream_state.sequence}"
                )
            events = tuple(stream_state.events)
            if events:
                oldest_sequence = events[0].sequence
                replay_truncated = request.after_sequence < oldest_sequence - 1
                replay = tuple(event for event in events if event.sequence > request.after_sequence)
                if replay:
                    replay_from = replay[0].sequence

        existing_id = client.subscriptions.get(key)
        if existing_id is not None:
            self.unsubscribe(session_id, SubscriptionClose(subscription_id=existing_id))

        subscription_id = f"sub-{uuid4()}"
        client.subscriptions[key] = subscription_id
        client.subscription_streams[subscription_id] = key
        client.last_seen = monotonic()

        opened = SubscriptionOpened(
            subscription_id=subscription_id,
            stream=request.stream,
            current_sequence=stream_state.sequence,
            replay_from=replay_from,
            replay_truncated=replay_truncated,
        )
        return opened, replay

    def unsubscribe(
        self,
        session_id: str,
        request: SubscriptionClose,
    ) -> SubscriptionClosed:
        client = self._client(session_id)
        key = client.subscription_streams.pop(request.subscription_id, None)
        if key is None:
            raise ValueError(f"unknown subscription {request.subscription_id!r}")
        client.subscriptions.pop(key, None)
        client.last_seen = monotonic()
        return SubscriptionClosed(subscription_id=request.subscription_id)

    async def next_event(self, session_id: str) -> ActivityEvent:
        client = self._client(session_id)
        if client.overrun:
            raise SlowClientSessionError(
                f"client session {session_id!r} could not consume activity fast enough"
            )
        event = await client.queue.get()
        if client.overrun:
            raise SlowClientSessionError(
                f"client session {session_id!r} could not consume activity fast enough"
            )
        return event

    def publish(
        self,
        kind: ActivityEventKind,
        streams: tuple[ActivityStreamRef, ...],
        *,
        request_id: str | None = None,
        build_id: str | None = None,
        project_session_id: str | None = None,
        actor_client_session_id: str | None = None,
        state: str | None = None,
        message: str | None = None,
        artifact_count: int | None = None,
        record_count: int | None = None,
        server_name: str | None = None,
        server_url: str | None = None,
    ) -> tuple[ActivityEvent, ...]:
        if not streams:
            return ()

        event_id = f"event-{uuid4()}"
        published: list[ActivityEvent] = []
        for stream in streams:
            key = self._stream_key(stream)
            state_store = self._streams.setdefault(key, _StreamState())
            state_store.sequence += 1
            event = ActivityEvent(
                event_id=event_id,
                stream=stream,
                sequence=state_store.sequence,
                kind=kind,
                request_id=request_id,
                build_id=build_id,
                project_session_id=project_session_id,
                actor_client_session_id=actor_client_session_id,
                state=state,
                message=message,
                artifact_count=artifact_count,
                record_count=record_count,
                server_name=server_name,
                server_url=server_url,
            )
            state_store.events.append(event)
            while len(state_store.events) > self._max_events_per_stream:
                state_store.events.popleft()
            published.append(event)

            for client in self._clients.values():
                if key not in client.subscriptions or client.overrun:
                    continue
                try:
                    client.queue.put_nowait(event)
                except asyncio.QueueFull:
                    client.overrun = True

        return tuple(published)

    def _client(self, session_id: str) -> _ClientState:
        client = self._clients.get(session_id)
        if client is None:
            raise ClientSessionNotFoundError(f"unknown client session {session_id!r}")
        return client
