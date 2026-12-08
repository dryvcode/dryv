"""Environment preparation operation exposed by the client-facing API."""

from __future__ import annotations

from dataclasses import dataclass

from dryv.engine.contracts.engine import PrepareRequest, PrepareResult

from dryv.api.engine import EnginePort


@dataclass(slots=True)
class PrepareOperation:
    engine: EnginePort

    async def execute(self, request: PrepareRequest) -> PrepareResult:
        result = await self.engine.prepare(request)
        if result.request_id != request.request_id:
            raise RuntimeError("engine preparation result returned a different request_id")
        return result
