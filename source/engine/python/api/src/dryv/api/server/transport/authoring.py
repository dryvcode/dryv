"""WebSocket transport for client-executed authoring compiler streams."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator

from aiohttp import WSCloseCode, WSMsgType, web

from dryv.api.activity import ActivityHub
from dryv.api.authoring import (
    AuthoringStreamBridge,
    RuntimeAuthoringIngestionAdapter,
)
from dryv.api.contracts.api import ActivityEventKind
from dryv.api.server.activity import activity_context, publish_activity
from dryv.api.server.observability import debug_enabled, log


async def _compiler_frames(
    socket: web.WebSocketResponse,
) -> AsyncIterator[str]:
    async for message in socket:
        if message.type is WSMsgType.BINARY:
            raise TypeError("authoring protocol frames must be text JSONL messages")
        if message.type is not WSMsgType.TEXT:
            return
        frame = str(message.data)
        yield frame
        try:
            payload = json.loads(frame)
        except json.JSONDecodeError:
            # Runtime ingestion will report the precise protocol error for this frame.
            return
        if isinstance(payload, dict) and payload.get("type") in {"end", "error", "cancelled"}:
            return


def create_authoring_routes(
    runtime: RuntimeAuthoringIngestionAdapter,
    activity: ActivityHub | None = None,
) -> web.RouteTableDef:
    routes = web.RouteTableDef()
    bridge = AuthoringStreamBridge(runtime)

    @routes.get("/v1/authoring/{session_id}/{build_id}")
    async def ingest_authoring(request: web.Request) -> web.StreamResponse:
        session_id = request.match_info["session_id"]
        build_id = request.match_info["build_id"]
        context = activity_context(request, activity, build_id=build_id)
        socket = web.WebSocketResponse(max_msg_size=bridge.max_frame_bytes)
        await socket.prepare(request)
        publish_activity(activity, context, ActivityEventKind.AUTHORING_STARTED)
        log(
            logging.DEBUG,
            "Authoring",
            "Compiler stream connected",
            details=(("session", session_id), ("build", build_id)),
        )

        try:
            completion = await bridge.ingest(
                session_id=session_id,
                build_id=build_id,
                frames=_compiler_frames(socket),
            )
            publish_activity(
                activity,
                context,
                ActivityEventKind.AUTHORING_COMPLETED,
                state="accepted",
                record_count=completion.item_count,
            )
            log(
                logging.INFO,
                "Authoring",
                "Canonical Runtime IR accepted",
                details=(
                    ("session", session_id),
                    ("build", build_id),
                    ("records", completion.item_count),
                    ("digest", completion.digest),
                ),
            )
            await socket.send_str(
                json.dumps(
                    {
                        "type": "authoring.completed",
                        "sessionId": session_id,
                        "buildId": build_id,
                        "itemCount": completion.item_count,
                        "digest": completion.digest,
                    },
                    separators=(",", ":"),
                )
            )
            await socket.close()
        except Exception as exc:
            message = str(exc) or type(exc).__name__
            publish_activity(
                activity,
                context,
                ActivityEventKind.AUTHORING_FAILED,
                message=message,
            )
            log(
                logging.ERROR,
                "Authoring",
                "Compiler stream failed",
                details=(
                    ("session", session_id),
                    ("build", build_id),
                    ("error", message),
                ),
                exc_info=debug_enabled(),
            )
            if not socket.closed:
                await socket.send_str(
                    json.dumps(
                        {
                            "type": "authoring.failed",
                            "sessionId": session_id,
                            "buildId": build_id,
                            "message": message,
                        },
                        separators=(",", ":"),
                    )
                )
                await socket.close(
                    code=WSCloseCode.PROTOCOL_ERROR,
                    message=b"authoring ingestion failed",
                )
        return socket

    @routes.delete("/v1/authoring/{session_id}/{build_id}")
    async def discard_authoring(request: web.Request) -> web.Response:
        session_id = request.match_info["session_id"]
        build_id = request.match_info["build_id"]
        context = activity_context(request, activity, build_id=build_id)
        runtime.discard(session_id, build_id)
        publish_activity(activity, context, ActivityEventKind.BUILD_DISCARDED)
        log(
            logging.DEBUG,
            "Authoring",
            "Discarded authored build",
            details=(("session", session_id), ("build", build_id)),
        )
        return web.Response(status=204)

    return routes
