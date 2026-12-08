"""Template demand analysis, validation, and preparation."""

from .analysis import AnalysisCache, TemplateAnalyzer, validate_analysis
from .paths import (
    ContextPath,
    ContextRequestError,
    DeclaredInput,
    InvocationEnvelope,
    PathSegment,
    ValidatedPath,
    ValidatedRequirements,
    parse_path,
    validate_path,
    validate_requirements,
)
from .preparation import (
    PreparedTemplateAnalysis,
    TemplatePreparationError,
    TemplatePreparationService,
    build_invocation_envelope,
    build_template_snapshot,
)

__all__ = [
    "AnalysisCache",
    "ContextPath",
    "ContextRequestError",
    "DeclaredInput",
    "InvocationEnvelope",
    "PathSegment",
    "PreparedTemplateAnalysis",
    "TemplateAnalyzer",
    "TemplatePreparationError",
    "TemplatePreparationService",
    "ValidatedPath",
    "ValidatedRequirements",
    "build_invocation_envelope",
    "build_template_snapshot",
    "parse_path",
    "validate_analysis",
    "validate_path",
    "validate_requirements",
]
