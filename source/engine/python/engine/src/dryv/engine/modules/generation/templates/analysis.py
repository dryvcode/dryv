from __future__ import annotations

from collections import OrderedDict
from typing import Protocol

from dryv.engine.contracts.generation.templates import (
    TemplateAnalysisRequest,
    TemplateAnalysisResult,
    TemplateSnapshot,
)


class TemplateAnalyzer(Protocol):
    async def analyze(self, request: TemplateAnalysisRequest) -> TemplateAnalysisResult: ...


def validate_analysis(snapshot: TemplateSnapshot, result: TemplateAnalysisResult) -> None:
    if result.identity != snapshot.identity:
        raise ValueError("analysis snapshot mismatch; re-analyze")
    resources = {r.source: r.digest for r in snapshot.resources}
    sources = tuple(d.source for d in result.dependencies)
    if sources != tuple(sorted(set(sources))):
        raise ValueError("analysis dependencies must be unique and sorted")
    for dependency in result.dependencies:
        if resources.get(dependency.source) != dependency.digest:
            raise ValueError("analysis dependency is outside the immutable snapshot")
    if any(d.severity == "error" for d in result.diagnostics):
        raise ValueError("; ".join(d.message for d in result.diagnostics if d.severity == "error"))


class AnalysisCache:
    """Bounded template-only cache. Invocation validation is never cached here."""

    def __init__(self, limit: int = 128) -> None:
        if limit < 1:
            raise ValueError("analysis cache limit must be positive")
        self.limit = limit
        self._entries: OrderedDict[str, TemplateAnalysisResult] = OrderedDict()

    async def analyze(
        self, snapshot: TemplateSnapshot, provider: TemplateAnalyzer
    ) -> TemplateAnalysisResult:
        if not (
            snapshot.provider.analysis and snapshot.provider.strict and snapshot.provider.hermetic
        ):
            raise ValueError("renderer does not support strict hermetic analyzed generation")
        key = snapshot.identity.digest
        if key in self._entries:
            self._entries.move_to_end(key)
            return self._entries[key]
        result = await provider.analyze(TemplateAnalysisRequest(snapshot=snapshot))
        validate_analysis(snapshot, result)
        self._entries[key] = result
        if len(self._entries) > self.limit:
            self._entries.popitem(last=False)
        return result
