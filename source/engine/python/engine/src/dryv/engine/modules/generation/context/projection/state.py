from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypeAlias

from .models import ProjectedObject
from .requests import RequestedField, RequestedRoot
from .session_error import ContextProjectionError

RequestNode: TypeAlias = RequestedField | RequestedRoot


@dataclass(frozen=True, slots=True)
class ProjectionCacheKey:
    context_type: str
    semantic_identity: str
    request: RequestNode


@dataclass(slots=True)
class ProjectionState:
    """Per-file bounded memoization and recursive-resolution guard."""

    _active: set[ProjectionCacheKey] = field(default_factory=set)
    _cache: dict[ProjectionCacheKey, ProjectedObject] = field(default_factory=dict)
    cache_hits: int = 0
    cache_misses: int = 0

    def resolve(
        self,
        key: ProjectionCacheKey,
        resolver: Callable[[], ProjectedObject],
    ) -> ProjectedObject:
        cached = self._cache.get(key)
        if cached is not None:
            self.cache_hits += 1
            return cached
        self.cache_misses += 1
        if key in self._active:
            raise ContextProjectionError(
                "context.resolution.bounded",
                (
                    f"recursive context resolution exceeded its bounded request at "
                    f"{key.semantic_identity!r} ({key.context_type})"
                ),
            )

        self._active.add(key)
        try:
            resolved = resolver()
        finally:
            self._active.remove(key)

        self._cache[key] = resolved
        return resolved
