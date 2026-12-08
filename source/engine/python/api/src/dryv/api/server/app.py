"""Assemble the client-facing Dryv API application."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable

from aiohttp import web
from aiohttp.typedefs import Middleware

from dryv.api.activity import ActivityHub
from dryv.api.authoring import RuntimeAuthoringIngestionAdapter
from dryv.api.contracts.api import (
    ActivityEventKind,
    ActivityStreamKind,
    ActivityStreamRef,
    ApiTemplateServerInfo,
)
from dryv.api.engine import EnginePort, TemplateRendererAdapter
from dryv.api.server.limits import GenerationLimits, GenerationSlots
from dryv.api.workspace_sync import WorkspaceSyncStore

from .observability import log, request_logging_middleware
from .request_origin import RequestOriginPolicy, allowed_hosts_from_env, request_origin_middleware
from .tracing import NullUsageRecorder, UsageRecorder, tracing_middleware
from .transport import (
    create_authoring_routes,
    create_http_routes,
    create_ir_routes,
    create_session_routes,
    create_websocket_routes,
)
from .transport.migrations import MigrationEnginePort, create_migration_routes

DEFAULT_CLIENT_MAX_SIZE_BYTES = 64 * 1024 * 1024


def create_app(
    engine: EnginePort,
    *,
    template_renderer: TemplateRendererAdapter | None = None,
    client_max_size: int = DEFAULT_CLIENT_MAX_SIZE_BYTES,
    generation_limits: GenerationLimits | None = None,
    usage_recorder: UsageRecorder | None = None,
    allowed_hosts: Iterable[str] | None = None,
) -> web.Application:
    """Build the API application.

    ``allowed_hosts`` lists non-loopback host names the server answers to (for example the
    internal ``engine`` host of a container network). ``None`` reads ``DRYV_API_ALLOWED_HOSTS``.
    """
    if not isinstance(engine, EnginePort):
        raise TypeError("engine must satisfy EnginePort")
    if client_max_size <= 0:
        raise ValueError("client_max_size must be positive")
    generation_slots = GenerationSlots(generation_limits)

    middlewares: list[Middleware] = [request_logging_middleware]
    recorder = usage_recorder if usage_recorder is not None else NullUsageRecorder()
    middlewares.insert(0, tracing_middleware(recorder))
    # First: refuse foreign Host and cross-site Origin before any other work (HTTP and WebSocket).
    hosts = allowed_hosts_from_env() if allowed_hosts is None else tuple(allowed_hosts)
    middlewares.insert(0, request_origin_middleware(RequestOriginPolicy(hosts)))
    app = web.Application(
        middlewares=middlewares,
        client_max_size=client_max_size,
    )
    activity = ActivityHub()
    workspace_store = WorkspaceSyncStore()
    authoring_runtime = RuntimeAuthoringIngestionAdapter()
    template_server_provider: Callable[[], tuple[ApiTemplateServerInfo, ...]] | None = None
    renderer_adapter = template_renderer
    if renderer_adapter is not None:

        def connected_template_servers() -> tuple[ApiTemplateServerInfo, ...]:
            return renderer_adapter.connected_servers

        template_server_provider = connected_template_servers

    app.add_routes(
        create_http_routes(
            engine,
            authoring_runtime,
            template_servers=template_server_provider,
            activity=activity,
            max_request_body_bytes=client_max_size,
            workspace_store=workspace_store,
        )
    )

    async def health(_request: web.Request) -> web.Response:
        # Public and cheap: used by container health checks and the deploy workflow.
        return web.json_response({"status": "ok", "service": "dryv-api"})

    app.add_routes([web.get("/health", health)])
    if isinstance(engine, MigrationEnginePort):
        app.add_routes(create_migration_routes(engine))
    app.add_routes(create_ir_routes(authoring_runtime))
    app.add_routes(create_session_routes(activity))
    app.add_routes(create_authoring_routes(authoring_runtime, activity))
    app.add_routes(
        create_websocket_routes(
            engine,
            authoring_runtime,
            activity,
            max_message_bytes=client_max_size,
            workspace_store=workspace_store,
            generation_slots=generation_slots,
        )
    )

    if renderer_adapter is not None:
        system_stream = ActivityStreamRef(kind=ActivityStreamKind.SYSTEM)

        async def connect_template_servers(application: web.Application) -> None:
            del application
            servers = await renderer_adapter.connect_all()
            for server in servers:
                activity.publish(
                    ActivityEventKind.TEMPLATE_SERVER_CONNECTED,
                    (system_stream,),
                    state="ready" if server.ready else "not_ready",
                    server_name=server.name,
                    server_url=server.url,
                )
            log(
                logging.INFO,
                "Renderer",
                "Connected %d template servers",
                len(servers),
                details=tuple(
                    (
                        server.name,
                        f"{server.version} · {server.url} · ws={server.websocket_url}",
                    )
                    for server in servers
                ),
            )

        async def close_template_servers(application: web.Application) -> None:
            del application
            for server in renderer_adapter.connected_servers:
                activity.publish(
                    ActivityEventKind.TEMPLATE_SERVER_DISCONNECTED,
                    (system_stream,),
                    state="shutdown",
                    server_name=server.name,
                    server_url=server.url,
                )
            await renderer_adapter.close()
            log(logging.DEBUG, "Renderer", "Template renderer adapter closed")

        app.on_startup.append(connect_template_servers)
        app.on_cleanup.append(close_template_servers)

    return app
