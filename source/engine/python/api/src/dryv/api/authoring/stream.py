from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class AuthoringIngestionCompletion:
    completed: bool
    item_count: int | None = None
    digest: str | None = None


@runtime_checkable
class RuntimeAuthoringIngestionPort(Protocol):
    async def ingest_frame(self, session_id: str, build_id: str, frame: str) -> None:
        """Consume one complete authoring protocol frame."""
        ...

    async def finalize(self, session_id: str, build_id: str) -> AuthoringIngestionCompletion:
        """Apply the explicit completion/global-validation barrier."""
        ...

    async def cancel(self, session_id: str, build_id: str) -> None:
        """Cancel incomplete ingestion and release its bounded state."""
        ...


class AuthoringStreamError(RuntimeError):
    """Raised when a compiler stream cannot be safely ingested."""


@dataclass(slots=True)
class AuthoringStreamBridge:
    runtime: RuntimeAuthoringIngestionPort
    max_frame_bytes: int = 1024 * 1024

    async def ingest(
        self,
        *,
        session_id: str,
        build_id: str,
        frames: AsyncIterator[str],
    ) -> AuthoringIngestionCompletion:
        if not session_id.strip() or not build_id.strip():
            raise ValueError("session_id and build_id must not be empty")
        if self.max_frame_bytes <= 0:
            raise ValueError("max_frame_bytes must be positive")

        try:
            async for frame in frames:
                if not frame.strip():
                    raise AuthoringStreamError("authoring protocol frame must not be empty")
                if len(frame.encode("utf-8")) > self.max_frame_bytes:
                    raise AuthoringStreamError(
                        f"authoring protocol frame exceeds {self.max_frame_bytes} bytes"
                    )
                # The await is intentional backpressure: no unbounded intermediate queue.
                await self.runtime.ingest_frame(session_id, build_id, frame)

            completion = await self.runtime.finalize(session_id, build_id)
            if not completion.completed:
                raise AuthoringStreamError(
                    "authoring stream ended without a completed Runtime ingestion barrier"
                )
            return completion
        except asyncio.CancelledError:
            await self.runtime.cancel(session_id, build_id)
            raise
        except Exception:
            await self.runtime.cancel(session_id, build_id)
            raise
