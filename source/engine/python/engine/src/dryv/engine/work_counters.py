"""Count how often selected pieces of work run during one request.

Speed problems in the Engine have mostly been the same work done again: parsing the Runtime IR several times,
re-reading a pack resource for every artifact, hashing the same snapshot repeatedly. A count does not depend on
the speed of the machine, so tests can guard it and a generation trace can report it next to the stage times.

A request opens a scope with `work_counted()`. `count()` adds to the open scope and does nothing outside one,
so library code can call it freely. The scope lives in a `ContextVar`, which asyncio tasks and
`asyncio.to_thread` copy, so work in worker threads and render tasks lands in the request that started it. The
counts are plain integers keyed by a short dotted name.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

DOCUMENT_PARSE = "document.parse"
DOCUMENT_PAYLOAD_REUSE = "document.payload_reuse"
IR_VALIDATE = "document.ir_validate"
RESOURCE_READ = "resource.read"
DIGEST_COMPUTE = "digest.compute"
INDEX_BUILD = "semantic.index_build"


class WorkCounters:
    """Counts for one request; safe to add to from several threads."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counts: dict[str, int] = {}

    def add(self, name: str, amount: int = 1) -> None:
        with self._lock:
            self._counts[name] = self._counts.get(name, 0) + amount

    def get(self, name: str) -> int:
        with self._lock:
            return self._counts.get(name, 0)

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return dict(sorted(self._counts.items()))


_current: ContextVar[WorkCounters | None] = ContextVar("dryv_work_counters", default=None)


def count(name: str, amount: int = 1) -> None:
    """Add to the open request scope, if there is one."""
    scope = _current.get()
    if scope is not None:
        scope.add(name, amount)


def current_counts() -> dict[str, int]:
    """The counts of the open scope, or an empty mapping outside one."""
    scope = _current.get()
    return {} if scope is None else scope.snapshot()


@contextmanager
def work_counted() -> Iterator[WorkCounters]:
    """Open a counting scope; a scope opened inside another one counts separately."""
    scope = WorkCounters()
    token = _current.set(scope)
    try:
        yield scope
    finally:
        _current.reset(token)
