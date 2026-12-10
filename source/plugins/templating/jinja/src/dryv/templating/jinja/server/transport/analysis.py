from __future__ import annotations

from aiohttp import web
from dryv.api.plugins.templates.parsers import parse_json_object
from dryv.engine.contracts.generation.templates import (
    TemplateAnalysisRequest,
    TemplateRenderRequest,
    TemplateRenderResult,
)

from dryv.templating.jinja.rendering.analysis import analyze_snapshot, compiled_template
from dryv.templating.jinja.rendering.context import JsonObjectView
from dryv.templating.jinja.rendering.errors import RENDER_ERRORS, describe_render_error


def create_analysis_routes() -> web.RouteTableDef:
    routes = web.RouteTableDef()

    @routes.post("/analysis")
    async def analyze(request: web.Request) -> web.Response:
        try:
            parsed = TemplateAnalysisRequest.model_validate_json(await request.text())
            result = analyze_snapshot(parsed.snapshot)
            return web.Response(text=result.model_dump_json(), content_type="application/json")
        except RENDER_ERRORS as exc:
            raise web.HTTPBadRequest(text=describe_render_error(exc)) from exc

    @routes.post("/render")
    async def render(request: web.Request) -> web.Response:
        try:
            parsed = TemplateRenderRequest.model_validate_json(await request.text())
            # Analyze the supplied immutable snapshot before execution, including on cache-free servers.
            analyze_snapshot(parsed.snapshot)
            template = compiled_template(parsed.snapshot)
            context = JsonObjectView(parse_json_object(parsed.context.root, "render context"))
            result = TemplateRenderResult(
                request_id=parsed.request_id,
                identity=parsed.identity,
                content=template.render(context),
            )
            return web.Response(text=result.model_dump_json(), content_type="application/json")
        except RENDER_ERRORS as exc:
            raise web.HTTPBadRequest(text=describe_render_error(exc)) from exc

    return routes
