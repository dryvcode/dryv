"""Planning operation exposed by the client-facing API."""

from __future__ import annotations

from dataclasses import dataclass

from dryv.engine.contracts.engine import PlanRequest, PlanResult

from dryv.api.engine import EnginePort


@dataclass(slots=True)
class PlanOperation:
    engine: EnginePort

    async def execute(self, request: PlanRequest) -> PlanResult:
        result = await self.engine.plan(request)
        if result.request_id != request.request_id:
            raise RuntimeError("engine plan result returned a different request_id")
        return result
