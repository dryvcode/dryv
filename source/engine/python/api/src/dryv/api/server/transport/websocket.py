"""WebSocket transport for streamed client generation."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from dataclasses import replace

from aiohttp import WSCloseCode, WSMsgType, web
from dryv.engine.modules.generation.gc_pause import gc_paused

from dryv.api.activity import ActivityHub
from dryv.api.authoring import RuntimeAuthoringIngestionAdapter
from dryv.api.contracts.api import (
    API_PROTOCOL_VERSION,
    ActivityEventKind,
    GenerationCompleted,
    GenerationDiagnostic,
    GenerationFailed,
    GenerationStart,
    GenerationStarted,
)
from dryv.api.engine import EnginePort
from dryv.api.server.activity import ActivityContext, activity_context, publish_activity
from dryv.api.server.limits import GenerationSlots
from dryv.api.server.observability import debug_enabled, log
from dryv.api.server.operations import GenerateOperation
from dryv.api.server.protocol import encode_generation_event, encode_generation_event_async
from dryv.api.server.protocol.parsers import parse_generation_start
from dryv.api.workspace_sync import (
    WorkspaceSyncStore,
    materialize_workspace_refs,
    workspace_scope,
)

from .builds import materialize_build_request


async def _read_generation_start(
    socket: web.WebSocketResponse,
    materialize: Callable[[object], object] | None = None,
) -> GenerationStart | None:
    incoming = await socket.receive()
    if incoming.type is WSMsgType.BINARY:
        log(logging.WARNING, "WebSocket", "Generation rejected: binary start frame")
        await socket.close(
            code=WSCloseCode.UNSUPPORTED_DATA,
            message=b"generation protocol messages must be text JSON",
        )
        return None
    if incoming.type is WSMsgType.ERROR:
        log(
            logging.WARNING,
            "WebSocket",
            "Generation rejected: unreadable start frame",
            details=(("error", str(socket.exception())),),
        )
        return None
    if incoming.type is not WSMsgType.TEXT:
        log(logging.WARNING, "WebSocket", "Generation rejected: missing generation.start frame")
        await socket.close(
            code=WSCloseCode.PROTOCOL_ERROR,
            message=b"generation.start must be the first message",
        )
        return None

    try:
        value: object = json.loads(incoming.data)
        if materialize is not None:
            value = materialize(value)
        return parse_generation_start(value)
    except json.JSONDecodeError:
        error = "generation message must be valid JSON"
        log(
            logging.WARNING,
            "WebSocket",
            "Generation start rejected",
            details=(("error", error),),
        )
        await socket.close(
            code=WSCloseCode.PROTOCOL_ERROR,
            message=error.encode(),
        )
        return None
    except ValueError as exc:
        log(
            logging.WARNING,
            "WebSocket",
            "Generation start rejected",
            details=(("error", str(exc)),),
        )
        await socket.close(
            code=WSCloseCode.PROTOCOL_ERROR,
            message=str(exc).encode(),
        )
        return None


def _log_generation_event(event: object) -> None:
    if isinstance(event, GenerationStarted):
        log(
            logging.DEBUG,
            "Generate",
            "Generation started",
            details=(("request", event.request_id),),
        )
        return
    if isinstance(event, GenerationDiagnostic):
        diagnostic = event.diagnostic
        level = (
            logging.ERROR
            if diagnostic.severity == "error"
            else logging.WARNING
            if diagnostic.severity == "warning"
            else logging.INFO
        )
        log(
            level,
            "Generate",
            "%s: %s",
            diagnostic.code,
            diagnostic.message,
            details=(
                ("request", event.request_id),
                ("source", diagnostic.source or "engine"),
            ),
        )
        return
    if isinstance(event, GenerationFailed):
        log(
            logging.ERROR,
            "Generate",
            "Generation failed",
            details=(("request", event.request_id), ("error", event.message)),
        )
        return
    if isinstance(event, GenerationCompleted):
        details: list[tuple[str, str]] = [("request", event.request_id)]
        if event.trace is not None:
            metrics = {
                metric.name: metric.value
                for metric in event.trace.metrics
                if metric.artifact is None
            }
            details.append(("files", str(len(event.trace.artifacts))))
            for stage in ("validate", "plan", "render"):
                value = metrics.get(f"stage.{stage}")
                if value is not None:
                    details.append((stage, f"{value / 1000:.2f}s"))
            elapsed = metrics.get("generation.elapsed")
            if elapsed is not None:
                details.append(("total", f"{elapsed / 1000:.2f}s"))
            work = [
                f"{metric.name.removeprefix('work.')}={metric.value:g}"
                for metric in event.trace.metrics
                if metric.name.startswith("work.") and metric.artifact is None
            ]
            if work:
                details.append(("work", ", ".join(work)))
        if event.actions:
            details.append(("actions", ", ".join(action.id for action in event.actions)))
        log(logging.INFO, "Generate", "Generation completed", details=tuple(details))


def _publish_generation_event(
    activity: ActivityHub | None,
    context: ActivityContext,
    event: object,
) -> None:
    if isinstance(event, GenerationStarted):
        publish_activity(
            activity,
            context,
            ActivityEventKind.GENERATION_STARTED,
            request_id=event.request_id,
        )
        return
    if isinstance(event, GenerationDiagnostic):
        diagnostic = event.diagnostic
        publish_activity(
            activity,
            context,
            ActivityEventKind.GENERATION_DIAGNOSTIC,
            request_id=event.request_id,
            state=diagnostic.severity,
            message=f"{diagnostic.code}: {diagnostic.message}",
        )
        return
    if isinstance(event, GenerationFailed):
        publish_activity(
            activity,
            context,
            ActivityEventKind.GENERATION_FAILED,
            request_id=event.request_id,
            message=event.message,
        )
        return
    if isinstance(event, GenerationCompleted):
        publish_activity(
            activity,
            context,
            ActivityEventKind.GENERATION_COMPLETED,
            request_id=event.request_id,
            state="success",
        )


async def _stream_generation(
    socket: web.WebSocketResponse,
    operation: GenerateOperation,
    start: GenerationStart,
    activity: ActivityHub | None,
    context: ActivityContext,
    slots: GenerationSlots,
) -> None:
    if not await slots.acquire():
        event = GenerationFailed(
            start.request.request_id,
            "concurrent generation limit exceeded",
        )
        _log_generation_event(event)
        _publish_generation_event(activity, context, event)
        await socket.send_str(encode_generation_event(event))
        await socket.close(code=WSCloseCode.POLICY_VIOLATION)
        return

    async def stream() -> None:
        async for event in operation.events(start):
            _log_generation_event(event)
            _publish_generation_event(activity, context, event)
            encoded = await encode_generation_event_async(
                event,
                omit_completion_trace=start.omit_completion_trace,
                path_table=start.path_table,
            )
            frames = _frames(encoded, event.request_id)
            for frame in frames:
                await socket.send_str(frame)
            if isinstance(event, GenerationCompleted):
                log(
                    logging.INFO,
                    "Generate",
                    "Completion event sent",
                    details=(
                        ("request", event.request_id),
                        ("size", f"{len(encoded) / 1_000_000:.1f}M characters"),
                        ("frames", str(len(frames))),
                        ("trace", "omitted" if start.omit_completion_trace else "included"),
                        ("paths", "table" if start.path_table else "repeated"),
                    ),
                )

    # aiohttp answers a client's ping only while something is receiving, and generation only sends. Without a
    # reader a client that pings (the WebSocket default is every 20 s) sees no pong for the whole run and
    # drops the connection. The reader also ends when the client closes.
    async def drain() -> None:
        async for _ in socket:
            pass

    reader = asyncio.ensure_future(drain())
    try:
        try:
            # The completion event is built after the Engine returns; the collector stays paused until it is sent.
            with gc_paused():
                async with asyncio.timeout(slots.limits.generation_timeout_seconds):
                    await stream()
        except TimeoutError:
            event = GenerationFailed(start.request.request_id, "generation timed out")
            _log_generation_event(event)
            _publish_generation_event(activity, context, event)
            await socket.send_str(encode_generation_event(event))
    finally:
        reader.cancel()
        await asyncio.gather(reader, return_exceptions=True)
        await slots.release()
        if not socket.closed:
            await socket.close()


# Clients cap WebSocket message size (Bun: 16 MiB), and a large project's completion event
# carries evidence for every artifact. Larger events go out as ordered `message.part` frames
# that the client joins before parsing; characters are at most 4 UTF-8 bytes each.
_MAX_FRAME_CHARACTERS = 1024 * 1024


def _frames(encoded: str, request_id: str) -> list[str]:
    if len(encoded) <= _MAX_FRAME_CHARACTERS:
        return [encoded]
    parts = [
        encoded[start : start + _MAX_FRAME_CHARACTERS]
        for start in range(0, len(encoded), _MAX_FRAME_CHARACTERS)
    ]
    return [
        json.dumps(
            {
                "api_version": API_PROTOCOL_VERSION,
                "request_id": request_id,
                "type": "message.part",
                "index": index,
                "total": len(parts),
                "data": part,
            },
            separators=(",", ":"),
            ensure_ascii=False,
        )
        for index, part in enumerate(parts)
    ]


def create_websocket_routes(
    engine: EnginePort,
    authoring_runtime: RuntimeAuthoringIngestionAdapter | None = None,
    activity: ActivityHub | None = None,
    max_message_bytes: int = 4 * 1024 * 1024,
    workspace_store: WorkspaceSyncStore | None = None,
    generation_slots: GenerationSlots | None = None,
) -> web.RouteTableDef:
    runtime = authoring_runtime or RuntimeAuthoringIngestionAdapter()
    routes = web.RouteTableDef()
    operation = GenerateOperation(engine)
    sync_store = workspace_store or WorkspaceSyncStore()
    slots = generation_slots or GenerationSlots()

    def materialize_synced_payload(request: web.Request, payload: object) -> object:
        scope = workspace_scope(
            request.query.get("projectSession"),
            request.query.get("clientSession"),
        )
        if isinstance(payload, dict) and isinstance(payload.get("request"), dict):
            materialized = dict(payload)
            materialized["request"] = materialize_workspace_refs(
                payload["request"], sync_store, scope
            )
            return materialized
        return materialize_workspace_refs(payload, sync_store, scope)

    @routes.get("/v1/generate")
    async def generate(request: web.Request) -> web.StreamResponse:
        context = activity_context(request, activity)
        socket = web.WebSocketResponse(max_msg_size=max_message_bytes)
        await socket.prepare(request)
        start = await _read_generation_start(
            socket,
            lambda payload: materialize_synced_payload(request, payload),
        )
        if start is not None:
            await _stream_generation(
                socket,
                operation,
                start,
                activity,
                context,
                slots,
            )
        return socket

    @routes.get("/v1/builds/{session_id}/{build_id}/generate")
    async def generate_authored_build(request: web.Request) -> web.StreamResponse:
        session_id = request.match_info["session_id"]
        build_id = request.match_info["build_id"]
        context = activity_context(request, activity, build_id=build_id)
        socket = web.WebSocketResponse(max_msg_size=max_message_bytes)
        await socket.prepare(request)
        start = await _read_generation_start(
            socket,
            lambda payload: materialize_synced_payload(request, payload),
        )
        if start is None:
            return socket

        try:
            project = materialize_build_request(request, start.request.project, runtime)
            engine_request = start.request.model_copy(update={"project": project})
            resolved_start = replace(start, request=engine_request)
        except Exception as exc:
            message = str(exc) or type(exc).__name__
            publish_activity(
                activity,
                context,
                ActivityEventKind.GENERATION_FAILED,
                request_id=start.request.request_id,
                message=message,
            )
            log(
                logging.ERROR,
                "Generate",
                "Authored build unavailable",
                details=(
                    ("session", session_id),
                    ("build", build_id),
                    ("error", message),
                ),
                exc_info=debug_enabled(),
            )
            await socket.close(
                code=WSCloseCode.PROTOCOL_ERROR,
                message=message.encode(),
            )
            return socket

        await _stream_generation(
            socket,
            operation,
            resolved_start,
            activity,
            context,
            slots,
        )
        return socket

    return routes
