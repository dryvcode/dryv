"""Persistent client-session WebSocket transport."""

from __future__ import annotations

import asyncio
import logging

from aiohttp import WSCloseCode, WSMsgType, web

from dryv.api.activity import ActivityHub, ClientSessionNotFoundError, SlowClientSessionError
from dryv.api.contracts.api import (
    CLIENT_HEARTBEAT_TIMEOUT_SECONDS,
    ClientHeartbeat,
    ClientHello,
    SubscriptionClose,
    SubscriptionRequest,
)
from dryv.api.server.observability import log
from dryv.api.server.protocol.session import (
    ClientSessionError,
    encode_activity_event,
    encode_heartbeat_ack,
    encode_session_error,
    encode_session_opened,
    encode_subscription_closed,
    encode_subscription_opened,
    parse_client_session_message_text,
)

_HELLO_TIMEOUT_SECONDS = 10


async def _send(
    socket: web.WebSocketResponse,
    lock: asyncio.Lock,
    payload: str,
) -> None:
    async with lock:
        if not socket.closed:
            await socket.send_str(payload)


async def _activity_sender(
    socket: web.WebSocketResponse,
    lock: asyncio.Lock,
    hub: ActivityHub,
    session_id: str,
) -> None:
    while not socket.closed:
        event = await hub.next_event(session_id)
        await _send(socket, lock, encode_activity_event(event))


def create_session_routes(
    hub: ActivityHub,
) -> web.RouteTableDef:
    routes = web.RouteTableDef()

    @routes.get("/v1/session")
    async def client_session(request: web.Request) -> web.StreamResponse:
        socket = web.WebSocketResponse(heartbeat=20, autoping=True)
        await socket.prepare(request)
        send_lock = asyncio.Lock()
        session_id: str | None = None
        sender: asyncio.Task[None] | None = None

        try:
            try:
                first = await socket.receive(timeout=_HELLO_TIMEOUT_SECONDS)
            except TimeoutError:
                await _send(
                    socket,
                    send_lock,
                    encode_session_error(
                        ClientSessionError(
                            code="session.hello_timeout",
                            message="client.hello was not received in time",
                        )
                    ),
                )
                await socket.close(code=WSCloseCode.POLICY_VIOLATION)
                return socket

            if first.type is not WSMsgType.TEXT:
                await _send(
                    socket,
                    send_lock,
                    encode_session_error(
                        ClientSessionError(
                            code="session.hello_required",
                            message="client.hello must be the first text message",
                        )
                    ),
                )
                await socket.close(code=WSCloseCode.PROTOCOL_ERROR)
                return socket

            try:
                hello = parse_client_session_message_text(str(first.data))
            except ValueError as exc:
                await _send(
                    socket,
                    send_lock,
                    encode_session_error(
                        ClientSessionError(code="session.invalid_message", message=str(exc))
                    ),
                )
                await socket.close(code=WSCloseCode.PROTOCOL_ERROR)
                return socket

            if not isinstance(hello, ClientHello):
                await _send(
                    socket,
                    send_lock,
                    encode_session_error(
                        ClientSessionError(
                            code="session.hello_required",
                            message="client.hello must be the first message",
                        )
                    ),
                )
                await socket.close(code=WSCloseCode.PROTOCOL_ERROR)
                return socket

            opened = hub.open_client(hello)
            session_id = opened.session_id
            await _send(socket, send_lock, encode_session_opened(opened))
            sender = asyncio.create_task(
                _activity_sender(socket, send_lock, hub, session_id),
                name=f"dryv-client-session-{session_id}",
            )
            log(
                logging.INFO,
                "Client",
                "Client connected",
                details=(
                    ("session", session_id),
                    ("client", hello.client_id),
                    ("kind", hello.kind.value),
                    ("version", hello.version),
                ),
            )

            while not socket.closed:
                try:
                    incoming = await socket.receive(timeout=CLIENT_HEARTBEAT_TIMEOUT_SECONDS)
                except TimeoutError:
                    await _send(
                        socket,
                        send_lock,
                        encode_session_error(
                            ClientSessionError(
                                code="session.heartbeat_timeout",
                                message="client heartbeat lease expired",
                            )
                        ),
                    )
                    await socket.close(code=WSCloseCode.GOING_AWAY)
                    break

                if incoming.type in {
                    WSMsgType.CLOSE,
                    WSMsgType.CLOSED,
                    WSMsgType.CLOSING,
                }:
                    break
                if incoming.type is WSMsgType.ERROR:
                    break
                if incoming.type is not WSMsgType.TEXT:
                    continue

                try:
                    message = parse_client_session_message_text(str(incoming.data))
                    hub.touch(session_id)
                    if isinstance(message, ClientHeartbeat):
                        ack = hub.heartbeat(session_id, message.sequence)
                        await _send(socket, send_lock, encode_heartbeat_ack(ack))
                        continue
                    if isinstance(message, SubscriptionRequest):
                        subscription, replay = hub.subscribe(session_id, message)
                        await _send(
                            socket,
                            send_lock,
                            encode_subscription_opened(subscription),
                        )
                        for event in replay:
                            await _send(
                                socket,
                                send_lock,
                                encode_activity_event(event),
                            )
                        continue
                    if isinstance(message, SubscriptionClose):
                        closed = hub.unsubscribe(session_id, message)
                        await _send(
                            socket,
                            send_lock,
                            encode_subscription_closed(closed),
                        )
                        continue
                    raise ValueError("client.hello may only be sent once")
                except (ValueError, ClientSessionNotFoundError) as exc:
                    await _send(
                        socket,
                        send_lock,
                        encode_session_error(
                            ClientSessionError(
                                code="session.invalid_message",
                                message=str(exc),
                            )
                        ),
                    )
        except SlowClientSessionError as exc:
            log(
                logging.WARNING,
                "Client",
                "Client session disconnected as slow consumer",
                details=(("session", session_id or "unknown"), ("error", str(exc))),
            )
            if not socket.closed:
                await socket.close(code=WSCloseCode.TRY_AGAIN_LATER)
        finally:
            if sender is not None:
                sender.cancel()
                try:
                    await sender
                except asyncio.CancelledError:
                    pass
                except (ClientSessionNotFoundError, SlowClientSessionError):
                    pass
            if session_id is not None:
                hub.close_client(session_id)
                log(
                    logging.INFO,
                    "Client",
                    "Client disconnected",
                    details=(("session", session_id),),
                )
            if not socket.closed:
                await socket.close()

        return socket

    return routes
