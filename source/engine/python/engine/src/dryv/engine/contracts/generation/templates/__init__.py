"""Versioned, immutable template analysis and rendering transport contracts."""

from .protocol import (
    AnalysisIdentity,
    ContextRequirementSet,
    ExactContextRequirement,
    RendererConfiguration,
    RendererContext,
    RendererProvider,
    SubtreeContextRequirement,
    TemplateAnalysisRequest,
    TemplateAnalysisResult,
    TemplateDependency,
    TemplateDiagnostic,
    TemplateRenderRequest,
    TemplateRenderResult,
    TemplateResource,
    TemplateSnapshot,
    TemplateSourceSpan,
)

__all__ = [
    "AnalysisIdentity",
    "ContextRequirementSet",
    "ExactContextRequirement",
    "RendererConfiguration",
    "RendererContext",
    "RendererProvider",
    "SubtreeContextRequirement",
    "TemplateAnalysisRequest",
    "TemplateAnalysisResult",
    "TemplateDependency",
    "TemplateDiagnostic",
    "TemplateRenderRequest",
    "TemplateRenderResult",
    "TemplateResource",
    "TemplateSnapshot",
    "TemplateSourceSpan",
]
