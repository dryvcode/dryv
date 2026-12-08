"""Runtime IR file export transport."""

from __future__ import annotations

from io import BytesIO
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from aiohttp import web
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.serialization import RuntimeIRFormat, serialize_ir

from dryv.api.authoring import RuntimeAuthoringIngestionAdapter
from dryv.api.contracts.api import ApiError
from dryv.api.server.protocol import encode_api_error

_FORMATS: tuple[tuple[RuntimeIRFormat, str, str], ...] = (
    ("yaml", "dryv.ir.yaml", "application/yaml"),
    ("json", "dryv.ir.json", "application/json"),
    ("jsonl", "dryv.ir.jsonl", "application/x-ndjson"),
)


def _error_response(message: str) -> web.Response:
    return web.Response(
        text=encode_api_error(ApiError(code="authoring.build_unavailable", message=message)),
        status=409,
        content_type="application/json",
    )


def _document(
    runtime: RuntimeAuthoringIngestionAdapter,
    request: web.Request,
) -> DryvIR | web.Response:
    try:
        return runtime.document(
            request.match_info["session_id"],
            request.match_info["build_id"],
        )
    except Exception as exc:
        return _error_response(str(exc) or type(exc).__name__)


def _file_response(
    document: DryvIR,
    format: RuntimeIRFormat,
    filename: str,
    content_type: str,
) -> web.Response:
    return web.Response(
        body=serialize_ir(document, format).encode("utf-8"),
        content_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _zip_info(filename: str) -> ZipInfo:
    info = ZipInfo(filename=filename, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = ZIP_STORED
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    return info


def _zip_bytes(document: DryvIR) -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, mode="w", compression=ZIP_STORED) as archive:
        for format, filename, _ in _FORMATS:
            archive.writestr(
                _zip_info(filename),
                serialize_ir(document, format).encode("utf-8"),
            )
    return buffer.getvalue()


def create_ir_routes(runtime: RuntimeAuthoringIngestionAdapter) -> web.RouteTableDef:
    """Create file-oriented routes for completed canonical Runtime IR builds."""

    routes = web.RouteTableDef()

    async def export_file(
        request: web.Request,
        format: RuntimeIRFormat,
        filename: str,
        content_type: str,
    ) -> web.Response:
        document = _document(runtime, request)
        if isinstance(document, web.Response):
            return document
        return _file_response(document, format, filename, content_type)

    @routes.get("/v1/builds/{session_id}/{build_id}/ir.yaml")
    async def export_yaml(request: web.Request) -> web.Response:
        return await export_file(request, "yaml", "dryv.ir.yaml", "application/yaml")

    @routes.get("/v1/builds/{session_id}/{build_id}/ir.json")
    async def export_json(request: web.Request) -> web.Response:
        return await export_file(request, "json", "dryv.ir.json", "application/json")

    @routes.get("/v1/builds/{session_id}/{build_id}/ir.jsonl")
    async def export_jsonl(request: web.Request) -> web.Response:
        return await export_file(
            request,
            "jsonl",
            "dryv.ir.jsonl",
            "application/x-ndjson",
        )

    @routes.get("/v1/builds/{session_id}/{build_id}/ir.zip")
    async def export_zip(request: web.Request) -> web.Response:
        document = _document(runtime, request)
        if isinstance(document, web.Response):
            return document
        return web.Response(
            body=_zip_bytes(document),
            content_type="application/zip",
            headers={"Content-Disposition": 'attachment; filename="dryv-ir.zip"'},
        )

    return routes
