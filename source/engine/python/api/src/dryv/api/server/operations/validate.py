"""Validation operation exposed by the client-facing API."""

from __future__ import annotations

from dataclasses import dataclass

from dryv.engine.contracts.engine import ValidateRequest, ValidationResult

from dryv.api.engine import EnginePort


@dataclass(slots=True)
class ValidateOperation:
    engine: EnginePort

    async def execute(self, request: ValidateRequest) -> ValidationResult:
        result = await self.engine.validate(request)
        if result.request_id != request.request_id:
            raise RuntimeError("engine validation result returned a different request_id")
        return result
