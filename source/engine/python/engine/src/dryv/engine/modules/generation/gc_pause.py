"""Pause the cyclic garbage collector while a large generation builds its result.

Generation allocates millions of long-lived objects (the trace alone is over a million), and CPython's collector
rescans the young and then all older generations as that heap grows: on a 5452-artifact project about 30% of
generation time. Nothing generation creates is cyclic garbage that needs collecting while it runs, so the
collector is paused for its duration and resumed (not forced) when the last concurrent generation ends.
"""

from __future__ import annotations

import gc
import threading
from collections.abc import Iterator
from contextlib import contextmanager

_lock = threading.Lock()
_active = 0
_was_enabled = True


@contextmanager
def gc_paused() -> Iterator[None]:
    """Pause garbage collection; nested and concurrent uses keep it paused until the last one ends."""
    global _active, _was_enabled
    with _lock:
        if _active == 0:
            _was_enabled = gc.isenabled()
            gc.disable()
        _active += 1
    try:
        yield
    finally:
        with _lock:
            _active -= 1
            if _active == 0 and _was_enabled:
                gc.enable()
