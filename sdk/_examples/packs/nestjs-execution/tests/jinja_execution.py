"""Local renderer transport for disposable generated SQL proofs."""

from dryv.engine.contracts.generation.templates import (
    RendererProvider,
    TemplateAnalysisRequest,
    TemplateAnalysisResult,
    TemplateRenderRequest,
    TemplateRenderResult,
)
from dryv.api.plugins.templates import parse_json_object
from dryv.templating.jinja.rendering.analysis import analyze_snapshot, compiled_template
from dryv.templating.jinja.rendering.context import JsonObjectView


class LocalJinja:
    async def provider(self, renderer: str) -> RendererProvider:
        return RendererProvider(name=renderer, version="0.1.0")

    async def analyze(self, request: TemplateAnalysisRequest) -> TemplateAnalysisResult:
        return analyze_snapshot(request.snapshot)

    async def render(self, request: TemplateRenderRequest) -> TemplateRenderResult:
        return TemplateRenderResult(
            request_id=request.request_id,
            identity=request.identity,
            content=compiled_template(request.snapshot).render(
                JsonObjectView(parse_json_object(request.context.root))
            ),
        )
