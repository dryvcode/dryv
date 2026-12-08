"""HTTP transport for client-facing Dryv API operations."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable

from aiohttp import web
from dryv.engine.contracts.engine import PlanRequest, ValidateRequest

from dryv.api.activity import ActivityHub
from dryv.api.authoring import RuntimeAuthoringIngestionAdapter
from dryv.api.contracts.api import (
    API_PROTOCOL_VERSION,
    API_SERVER_VERSION,
    CLIENT_SESSION_PROTOCOL_VERSION,
    ActivityEventKind,
    ApiClientSessionInfo,
    ApiError,
    ApiServerInfo,
    ApiServerKind,
    ApiTemplateServerInfo,
)
from dryv.api.engine import EnginePort
from dryv.api.server.activity import ActivityContext, activity_context, publish_activity
from dryv.api.server.observability import debug_enabled, log
from dryv.api.server.operations import PlanOperation, PrepareOperation, ValidateOperation
from dryv.api.server.protocol import (
    encode_api_error,
    encode_author_developer_result,
    encode_author_developer_test_result,
    encode_pack_developer_result,
    encode_plan_result,
    encode_prepare_result,
    encode_server_info,
    encode_validation_result,
    parse_author_developer_request,
    parse_pack_developer_request,
    parse_plan_request,
    parse_prepare_request,
    parse_validate_request,
)
from dryv.api.workspace_sync import (
    WorkspaceSyncStore,
    materialize_workspace_refs,
    workspace_scope,
)

from .builds import materialize_build_request

TemplateServerProvider = Callable[[], tuple[ApiTemplateServerInfo, ...]]


def _public_scheme(request: web.Request) -> str:
    """The scheme clients used, honouring a TLS-terminating proxy such as a Cloudflare Tunnel."""

    forwarded = request.headers.get("X-Forwarded-Proto", "").split(",")[0].strip().lower()
    return forwarded if forwarded in {"http", "https"} else request.scheme


def _json_response(payload: str, *, status: int = 200) -> web.Response:
    return web.Response(text=payload, status=status, content_type="application/json")


def _error_response(error: ApiError, *, status: int) -> web.Response:
    return _json_response(encode_api_error(error), status=status)


async def _read_json(request: web.Request) -> object:
    return await request.json(loads=json.loads)


def create_http_routes(
    engine: EnginePort,
    authoring_runtime: RuntimeAuthoringIngestionAdapter | None = None,
    *,
    template_servers: TemplateServerProvider | None = None,
    activity: ActivityHub | None = None,
    max_request_body_bytes: int | None = None,
    workspace_store: WorkspaceSyncStore | None = None,
) -> web.RouteTableDef:
    runtime = authoring_runtime or RuntimeAuthoringIngestionAdapter()
    routes = web.RouteTableDef()
    prepare_operation = PrepareOperation(engine)
    validate_operation = ValidateOperation(engine)
    plan_operation = PlanOperation(engine)
    sync_store = workspace_store or WorkspaceSyncStore()

    def sync_scope(request: web.Request) -> str:
        return workspace_scope(
            request.headers.get("Dryv-Project-Session"),
            request.headers.get("Dryv-Client-Session"),
        )

    async def synced_json(request: web.Request) -> object:
        payload = await _read_json(request)
        return materialize_workspace_refs(payload, sync_store, sync_scope(request))

    @routes.get("/")
    async def server_info(request: web.Request) -> web.Response:
        try:
            engine_capabilities = engine.capabilities()
            connected_template_servers = template_servers() if template_servers is not None else ()
            scheme = _public_scheme(request)
            ws_scheme = "wss" if scheme == "https" else "ws"
            info = ApiServerInfo(
                kind=ApiServerKind.DRYV_API,
                name="dryv-api",
                version=API_SERVER_VERSION,
                protocol_version=API_PROTOCOL_VERSION,
                capabilities=(
                    *engine_capabilities.operations,
                    *(
                        ("stream_generation",)
                        if "generate" in engine_capabilities.operations
                        else ()
                    ),
                    "authoring_stream",
                    "authored_build_continuation",
                    "template_server_discovery",
                    "client_sessions",
                    "activity_subscriptions",
                    "activity_replay",
                    "context_discovery",
                ),
                engine=engine_capabilities,
                url=f"{scheme}://{request.host}",
                template_servers=connected_template_servers,
                client_session=ApiClientSessionInfo(
                    protocol_version=CLIENT_SESSION_PROTOCOL_VERSION,
                    websocket_url=f"{ws_scheme}://{request.host}/v1/session",
                ),
                max_request_body_bytes=max_request_body_bytes,
            )
        except Exception as exc:
            message = str(exc).strip() or type(exc).__name__
            log(
                logging.ERROR,
                "Discovery",
                "API discovery failed — %s",
                message,
                exc_info=debug_enabled(),
            )
            return _error_response(
                ApiError(code="api.discovery_failed", message=message),
                status=500,
            )
        return _json_response(encode_server_info(info))

    @routes.get("/v1/context/catalog")
    async def context_catalog(_request: web.Request) -> web.Response:
        return _json_response(engine.context_catalog().model_dump_json())

    @routes.get("/v1/context/path")
    async def context_path(request: web.Request) -> web.Response:
        result = engine.context_path(request.query.get("path", ""))
        # An invalid path is a valid answer: the result carries the error, not the status.
        return _json_response(result.model_dump_json())

    @routes.post("/v1/developer/pack/validate")
    async def validate_pack_developer(request: web.Request) -> web.Response:
        try:
            developer_request = parse_pack_developer_request(await _read_json(request))
            result = await engine.validate_pack(developer_request)
        except (ValueError, json.JSONDecodeError) as exc:
            return _error_response(
                ApiError(code="api.invalid_request", message=str(exc)),
                status=400,
            )
        return _json_response(encode_pack_developer_result(result))

    @routes.post("/v1/developer/pack/test")
    async def test_pack_developer(request: web.Request) -> web.Response:
        try:
            developer_request = parse_pack_developer_request(await _read_json(request))
            result = await engine.test_pack(developer_request)
        except (ValueError, json.JSONDecodeError) as exc:
            return _error_response(
                ApiError(code="api.invalid_request", message=str(exc)),
                status=400,
            )
        return _json_response(encode_pack_developer_result(result))

    @routes.post("/v1/developer/author/validate")
    async def validate_author_developer(request: web.Request) -> web.Response:
        try:
            developer_request = parse_author_developer_request(await _read_json(request))
            result = engine.validate_author(developer_request)
        except (ValueError, json.JSONDecodeError) as exc:
            return _error_response(
                ApiError(code="api.invalid_request", message=str(exc)),
                status=400,
            )
        return _json_response(encode_author_developer_result(result))

    @routes.post("/v1/developer/author/test/{session_id}/{build_id}")
    async def test_author_developer(request: web.Request) -> web.Response:
        try:
            data = await _read_json(request)
            if not isinstance(data, dict):
                raise ValueError("author developer test request must be an object")
            request_id = data.get("request_id")
            scenario = data.get("scenario", "complete")
            if not isinstance(request_id, str) or not request_id.strip():
                raise ValueError("request_id must be a non-empty string")
            if not isinstance(scenario, str) or not scenario.strip():
                raise ValueError("scenario must be a non-empty string")
            document = runtime.document(
                request.match_info["session_id"],
                request.match_info["build_id"],
            )
            result = engine.test_author_document(
                request_id,
                document,
                scenario=scenario,
            )
        except (ValueError, json.JSONDecodeError) as exc:
            return _error_response(
                ApiError(code="api.invalid_request", message=str(exc)),
                status=400,
            )
        except Exception as exc:
            return _error_response(
                ApiError(code="authoring.build_unavailable", message=str(exc)),
                status=409,
            )
        return _json_response(encode_author_developer_test_result(result))

    @routes.post("/v1/workspace/inventory")
    async def workspace_inventory(request: web.Request) -> web.Response:
        try:
            data = await _read_json(request)
            if not isinstance(data, dict) or not isinstance(data.get("digests"), list):
                raise ValueError("workspace inventory requires digests array")
            digests = [item for item in data["digests"] if isinstance(item, str)]
            if len(digests) != len(data["digests"]):
                raise ValueError("workspace inventory digests must be strings")
        except (ValueError, json.JSONDecodeError) as exc:
            return _error_response(
                ApiError(code="api.invalid_request", message=str(exc)), status=400
            )
        missing = sync_store.missing(sync_scope(request), digests)
        return _json_response(
            json.dumps({"version": "dryv.workspace-sync/v1alpha1", "missing": missing})
        )

    @routes.post("/v1/workspace/blobs")
    async def workspace_blobs(request: web.Request) -> web.Response:
        try:
            data = await _read_json(request)
            if not isinstance(data, dict) or not isinstance(data.get("blobs"), list):
                raise ValueError("workspace blobs requires blobs array")
            uploaded = 0
            for item in data["blobs"]:
                if not isinstance(item, dict):
                    raise ValueError("workspace blob entry must be an object")
                digest = item.get("digest")
                content = item.get("content")
                if not isinstance(digest, str) or not isinstance(content, str):
                    raise ValueError("workspace blob digest and content must be strings")
                sync_store.put(sync_scope(request), digest, content.encode("utf-8"))
                uploaded += 1
        except (ValueError, json.JSONDecodeError) as exc:
            return _error_response(
                ApiError(code="api.invalid_request", message=str(exc)), status=400
            )
        return _json_response(
            json.dumps({"version": "dryv.workspace-sync/v1alpha1", "uploaded": uploaded})
        )

    @routes.post("/v1/prepare")
    async def prepare(request: web.Request) -> web.Response:
        try:
            engine_request = parse_prepare_request(await _read_json(request))
            context = activity_context(request, activity)
        except (ValueError, json.JSONDecodeError) as exc:
            return _error_response(
                ApiError(code="api.invalid_request", message=str(exc)),
                status=400,
            )

        publish_activity(
            activity,
            context,
            ActivityEventKind.PREPARE_STARTED,
            request_id=engine_request.request_id,
        )
        try:
            result = await prepare_operation.execute(engine_request)
        except Exception as exc:
            message = str(exc).strip() or type(exc).__name__
            publish_activity(
                activity,
                context,
                ActivityEventKind.PREPARE_FAILED,
                request_id=engine_request.request_id,
                message=message,
            )
            log(
                logging.ERROR,
                "Prepare",
                "Engine preparation failed request=%s — %s",
                engine_request.request_id,
                message,
                exc_info=debug_enabled(),
            )
            return _error_response(
                ApiError(
                    code="engine.preparation_failed",
                    message=message,
                    request_id=engine_request.request_id,
                ),
                status=500,
            )
        publish_activity(
            activity,
            context,
            ActivityEventKind.PREPARE_COMPLETED,
            request_id=engine_request.request_id,
            state=str(result.state),
        )
        return _json_response(encode_prepare_result(result))

    async def execute_validate(
        engine_request: ValidateRequest,
        context: ActivityContext,
    ) -> web.Response:
        publish_activity(
            activity,
            context,
            ActivityEventKind.VALIDATE_STARTED,
            request_id=engine_request.request_id,
        )
        try:
            result = await validate_operation.execute(engine_request)
        except Exception as exc:
            message = str(exc).strip() or type(exc).__name__
            publish_activity(
                activity,
                context,
                ActivityEventKind.VALIDATE_FAILED,
                request_id=engine_request.request_id,
                message=message,
            )
            log(
                logging.ERROR,
                "Validate",
                "Engine validation failed request=%s — %s",
                engine_request.request_id,
                message,
                exc_info=debug_enabled(),
            )
            return _error_response(
                ApiError(
                    code="engine.validation_failed",
                    message=message,
                    request_id=engine_request.request_id,
                ),
                status=500,
            )
        publish_activity(
            activity,
            context,
            ActivityEventKind.VALIDATE_COMPLETED,
            request_id=engine_request.request_id,
            state="valid" if result.valid else "invalid",
        )
        return _json_response(encode_validation_result(result))

    async def execute_plan(
        engine_request: PlanRequest,
        context: ActivityContext,
    ) -> web.Response:
        publish_activity(
            activity,
            context,
            ActivityEventKind.PLAN_STARTED,
            request_id=engine_request.request_id,
        )
        try:
            result = await plan_operation.execute(engine_request)
        except Exception as exc:
            message = str(exc).strip() or type(exc).__name__
            publish_activity(
                activity,
                context,
                ActivityEventKind.PLAN_FAILED,
                request_id=engine_request.request_id,
                message=message,
            )
            log(
                logging.ERROR,
                "Plan",
                "Engine planning failed request=%s — %s",
                engine_request.request_id,
                message,
                exc_info=debug_enabled(),
            )
            return _error_response(
                ApiError(
                    code="engine.plan_failed",
                    message=message,
                    request_id=engine_request.request_id,
                ),
                status=500,
            )
        publish_activity(
            activity,
            context,
            ActivityEventKind.PLAN_COMPLETED,
            request_id=engine_request.request_id,
            state="success" if result.success else "failed",
            artifact_count=len(result.artifacts),
        )
        return _json_response(encode_plan_result(result))

    @routes.post("/v1/validate")
    async def validate(request: web.Request) -> web.Response:
        try:
            engine_request = parse_validate_request(await synced_json(request))
            context = activity_context(request, activity)
        except (ValueError, json.JSONDecodeError) as exc:
            return _error_response(
                ApiError(code="api.invalid_request", message=str(exc)),
                status=400,
            )
        return await execute_validate(engine_request, context)

    @routes.post("/v1/builds/{session_id}/{build_id}/validate")
    async def validate_authored_build(request: web.Request) -> web.Response:
        build_id = request.match_info["build_id"]
        context = activity_context(request, activity, build_id=build_id)
        try:
            engine_request = parse_validate_request(await synced_json(request))
        except (ValueError, json.JSONDecodeError) as exc:
            return _error_response(
                ApiError(code="api.invalid_request", message=str(exc)),
                status=400,
            )
        try:
            engine_request = engine_request.model_copy(
                update={
                    "project": materialize_build_request(request, engine_request.project, runtime)
                }
            )
        except Exception as exc:
            message = str(exc) or type(exc).__name__
            publish_activity(
                activity,
                context,
                ActivityEventKind.VALIDATE_FAILED,
                request_id=engine_request.request_id,
                message=message,
            )
            log(
                logging.ERROR,
                "Authoring",
                "Build unavailable session=%s build=%s — %s",
                request.match_info["session_id"],
                build_id,
                message,
                exc_info=debug_enabled(),
            )
            return _error_response(
                ApiError(code="authoring.build_unavailable", message=message),
                status=409,
            )
        return await execute_validate(engine_request, context)

    @routes.post("/v1/plan")
    async def plan(request: web.Request) -> web.Response:
        try:
            engine_request = parse_plan_request(await synced_json(request))
            context = activity_context(request, activity)
        except (ValueError, json.JSONDecodeError) as exc:
            return _error_response(
                ApiError(code="api.invalid_request", message=str(exc)),
                status=400,
            )
        return await execute_plan(engine_request, context)

    @routes.post("/v1/builds/{session_id}/{build_id}/plan")
    async def plan_authored_build(request: web.Request) -> web.Response:
        build_id = request.match_info["build_id"]
        context = activity_context(request, activity, build_id=build_id)
        try:
            engine_request = parse_plan_request(await synced_json(request))
        except (ValueError, json.JSONDecodeError) as exc:
            return _error_response(
                ApiError(code="api.invalid_request", message=str(exc)),
                status=400,
            )
        try:
            engine_request = engine_request.model_copy(
                update={
                    "project": materialize_build_request(request, engine_request.project, runtime)
                }
            )
        except Exception as exc:
            message = str(exc) or type(exc).__name__
            publish_activity(
                activity,
                context,
                ActivityEventKind.PLAN_FAILED,
                request_id=engine_request.request_id,
                message=message,
            )
            log(
                logging.ERROR,
                "Authoring",
                "Build unavailable session=%s build=%s — %s",
                request.match_info["session_id"],
                build_id,
                message,
                exc_info=debug_enabled(),
            )
            return _error_response(
                ApiError(code="authoring.build_unavailable", message=message),
                status=409,
            )
        return await execute_plan(engine_request, context)

    return routes
