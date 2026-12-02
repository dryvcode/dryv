"""Process-wide generation limits for the Engine API.

The Engine needs no key or token: it runs on the user's machine or as an internal container.
These limits only protect the process itself.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GenerationLimits:
    concurrent_generations: int = 2
    generation_timeout_seconds: int = 300

    def __post_init__(self) -> None:
        if self.concurrent_generations <= 0:
            raise ValueError("concurrent_generations must be positive")
        if self.generation_timeout_seconds <= 0:
            raise ValueError("generation_timeout_seconds must be positive")


class GenerationSlots:
    """Bound the number of generations running at once in this process."""

    def __init__(self, limits: GenerationLimits | None = None) -> None:
        self.limits = limits or GenerationLimits()
        self._active = 0
        self._lock = asyncio.Lock()

    async def acquire(self) -> bool:
        async with self._lock:
            if self._active >= self.limits.concurrent_generations:
                return False
            self._active += 1
            return True

    async def release(self) -> None:
        async with self._lock:
            if self._active <= 0:
                raise RuntimeError("generation slot count underflow")
            self._active -= 1
