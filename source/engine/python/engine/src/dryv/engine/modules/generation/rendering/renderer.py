from __future__ import annotations

from typing import Protocol, runtime_checkable

from dryv.engine.contracts.generation.templates import (
    RendererProvider,
    TemplateAnalysisRequest,
    TemplateAnalysisResult,
)
from dryv.engine.contracts.generation.templates import (
    TemplateDiagnostic as RendererDiagnostic,
)
from dryv.engine.contracts.generation.templates import (
    TemplateRenderRequest as RendererRequest,
)
from dryv.engine.contracts.generation.templates import (
    TemplateRenderResult as RendererResponse,
)

__all__ = ["RendererDiagnostic", "RendererPort", "RendererRequest", "RendererResponse"]


@runtime_checkable
class RendererPort(Protocol):
    async def provider(self, renderer: str) -> RendererProvider: ...

    async def analyze(self, request: TemplateAnalysisRequest) -> TemplateAnalysisResult: ...

    async def render(self, request: RendererRequest) -> RendererResponse:
        """Render an analyzed immutable snapshot with explicit boundary context."""
        ...
