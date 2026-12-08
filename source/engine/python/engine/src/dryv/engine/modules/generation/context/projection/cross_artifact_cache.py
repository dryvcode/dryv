"""Share schema projections between the artifacts of one generation.

Many artifacts ask for the same part of the same schema. A schema projection reads the IR, the pack the artifact
belongs to and the request, so for a request that stays inside the semantic model the answer is the same for every
artifact of that pack. The cache is keyed by exactly those inputs and lives on the generation's shared inputs, so a
new plan starts empty.

A projection is only shared when its request cannot reach state that differs per artifact. That state is behind the
`generated` subtree (generated symbols and files resolve against the artifact being rendered). A request is
therefore kept out of the cache when it names `generated` anywhere, or asks for a whole subtree (which would include
it). `DRYV_ENGINE_PROJECTION_CACHE` controls it: `off` disables it, `verify` recomputes every hit and fails if the
shared answer differs from a fresh one, and anything else (the default) enables it.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from dryv.engine.work_counters import count

from .models import ProjectedObject
from .requests import RequestedField, RequestedRoot
from .session_error import ContextProjectionError
from .state import ProjectionCacheKey

if TYPE_CHECKING:
    from .session import ProjectionSession

PROJECTION_REUSE = "projection.schema_reuse"
_LIMIT = 50_000

CacheKey = tuple[str, int, str, "RequestedField | RequestedRoot"]


def cache_mode() -> str:
    mode = os.environ.get("DRYV_ENGINE_PROJECTION_CACHE", "on").strip().lower()
    return mode if mode in {"off", "verify"} else "on"


def is_shareable(request: RequestedField | RequestedRoot) -> bool:
    """True when the request stays inside the semantic model: no `generated` field and no whole subtree."""
    if request.subtree:
        return False
    return all(_field_shareable(child) for child in request.children)


def _field_shareable(request: RequestedField) -> bool:
    if request.name == "generated" or request.subtree:
        return False
    return all(_field_shareable(child) for child in request.children)


@dataclass(slots=True)
class ProjectionCache:
    """Shared schema projections of one generation."""

    mode: str = field(default_factory=cache_mode)
    _items: dict[CacheKey, ProjectedObject] = field(default_factory=dict)

    @property
    def enabled(self) -> bool:
        return self.mode != "off"

    def get(self, key: CacheKey) -> ProjectedObject | None:
        found = self._items.get(key)
        if found is not None:
            count(PROJECTION_REUSE)
        return found

    def put(self, key: CacheKey, value: ProjectedObject) -> None:
        if len(self._items) >= _LIMIT:
            self._items.clear()
        self._items[key] = value


def resolve_schema_projection(
    session: ProjectionSession,
    schema_id: str,
    request: RequestedField | RequestedRoot,
    compute: Callable[[], ProjectedObject],
) -> ProjectedObject:
    """The projection of one schema request: shared across artifacts when the request allows it.

    The per-file state still guards recursion and memoises within one artifact.
    """
    key = ProjectionCacheKey("schema", schema_id, request)
    shared = session.shared_projections
    if not (shared.enabled and is_shareable(request)):
        return session.state.resolve(key, compute)
    shared_key = (session.pack.activation, id(session.ir), schema_id, request)
    found = shared.get(shared_key)
    if found is not None:
        if shared.mode == "verify" and compute() != found:
            raise ContextProjectionError(
                "context.projection.shared_mismatch",
                f"shared schema projection of {schema_id!r} differs from a fresh one",
            )
        return found
    projected = session.state.resolve(key, compute)
    shared.put(shared_key, projected)
    return projected
