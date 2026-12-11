from __future__ import annotations

from dryv.engine.contracts.engine import (
    AuthorDeveloperRequest,
    AuthorDeveloperResult,
    AuthorDeveloperTestResult,
)
from dryv.engine.contracts.semantic import DryvIR

from .developer import evaluate_author_developer_ir, validate_author_developer


class AuthorDeveloperRuntimeMixin:
    """Standalone Author/Compiler validation and semantic conformance."""

    def validate_author(self, request: AuthorDeveloperRequest) -> AuthorDeveloperResult:
        return validate_author_developer(request)

    def test_author_document(
        self,
        request_id: str,
        document: DryvIR,
        *,
        scenario: str = "complete",
    ) -> AuthorDeveloperTestResult:
        return evaluate_author_developer_ir(request_id, document, scenario=scenario)
