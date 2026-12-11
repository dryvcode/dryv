"""Minimal engine-facing boundary consumed by Dryv API."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from dryv.engine.contracts.engine import (
    AuthorDeveloperRequest,
    AuthorDeveloperResult,
    AuthorDeveloperTestResult,
    ContextCatalog,
    ContextPathResult,
    EngineCapabilities,
    GenerateRequest,
    GenerationResult,
    PackDeveloperRequest,
    PackDeveloperResult,
    PackDeveloperTestResult,
    PlanRequest,
    PlanResult,
    PrepareRequest,
    PrepareResult,
    ValidateRequest,
    ValidationResult,
)
from dryv.engine.contracts.semantic import DryvIR


@runtime_checkable
class EnginePort(Protocol):
    """Public capability boundary required by the API."""

    def capabilities(self) -> EngineCapabilities:
        """Return the engine operations and contract versions it supports."""
        ...

    async def prepare(self, request: PrepareRequest) -> PrepareResult:
        """Resolve Dryv-owned environment requirements without machine-local actions."""
        ...

    async def validate(self, request: ValidateRequest) -> ValidationResult:
        """Validate supplied project/runtime inputs without generating output."""
        ...

    async def plan(self, request: PlanRequest) -> PlanResult:
        """Return an explainable generation plan without rendering output."""
        ...

    async def generate(self, request: GenerateRequest) -> GenerationResult:
        """Generate artifacts as data without mutating the caller's filesystem."""
        ...

    def context_catalog(self) -> ContextCatalog:
        """The template context vocabulary, derived from the engine's registries."""
        ...

    async def validate_pack(self, request: PackDeveloperRequest) -> PackDeveloperResult:
        """Validate a standalone pack through the Engine-owned developer harness."""
        ...

    async def test_pack(self, request: PackDeveloperRequest) -> PackDeveloperTestResult:
        """Render-test a standalone pack through the canonical developer harness."""
        ...

    def validate_author(self, request: AuthorDeveloperRequest) -> AuthorDeveloperResult:
        """Validate a standalone author/compiler manifest."""
        ...

    def test_author_document(
        self,
        request_id: str,
        document: DryvIR,
        *,
        scenario: str = "complete",
    ) -> AuthorDeveloperTestResult:
        """Compare compiled author output with an Engine-owned canonical scenario."""
        ...

    def context_path(self, path: str) -> ContextPathResult:
        """Resolve one canonical context path, or explain why it is invalid."""
        ...
