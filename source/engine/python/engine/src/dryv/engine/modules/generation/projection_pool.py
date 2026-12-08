"""Context projection in worker processes, for large generations.

Projecting the template context of one artifact is pure Python and, on a project with thousands of artifacts,
the biggest part of generation. It is independent per artifact, so it can run in other processes. The pool is
used only above a size threshold (smaller projects would pay the start-up for nothing), starts lazily, and
never changes the output: each worker rebuilds the plan from the same project (planning is deterministic, and
the plan fingerprint is checked), projects with the same code, and the parent consumes results in plan order.
Any failure or timeout makes the request fall back to projecting in the parent, with a warning.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import hashlib
import logging
import multiprocessing
import os
from collections.abc import Callable
from concurrent.futures import Executor, ProcessPoolExecutor
from dataclasses import dataclass

from dryv.engine.contracts.engine import EngineProject
from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    ExactContextRequirement,
    SubtreeContextRequirement,
)
from dryv.engine.modules.generation.context.projection import (
    ContextProjectionError,
    ContextProjectionResult,
    DemandDrivenContextProjector,
)
from dryv.engine.modules.generation.memo import ObjectMemo
from dryv.engine.modules.generation.planning import GenerationPlan, plan_project
from dryv.engine.modules.generation.templates.paths import validate_requirements
from dryv.engine.modules.generation.templates.preparation import build_invocation_envelope

_logger = logging.getLogger("dryv.projection_pool")

WORKERS_ENV = "DRYV_ENGINE_PROJECTION_WORKERS"
MAX_DEFAULT_WORKERS = 4
# Below this plan size the pool is not started: starting the workers and rebuilding the plan in each costs
# seconds of CPU, and each projection is about 2 ms.
MIN_ARTIFACTS = 4_000
MIN_ARTIFACTS_ENV = "DRYV_ENGINE_PROJECTION_MIN_ARTIFACTS"
TASK_TIMEOUT_SECONDS = 300.0
BATCH_SIZE = 16
BATCH_DELAY_SECONDS = 0.002


def configured_workers(explicit: int | None = None) -> int:
    """Worker count: the explicit setting, else the environment, else none. 0 or 1 means none.

    Off by default: on a 5452-artifact project the workers saved about 4% of generation time for about 700 MB.
    `suggested_workers()` is the count to pass when opting in."""
    value = explicit
    if value is None:
        raw = os.environ.get(WORKERS_ENV, "").strip()
        if raw:
            try:
                value = int(raw)
            except ValueError:
                _logger.warning("ignoring %s=%r: not an integer", WORKERS_ENV, raw)
    return value if value is not None and value >= 2 else 0


def suggested_workers() -> int:
    """min(4, CPUs - 1): what to use when opting in."""
    return min(MAX_DEFAULT_WORKERS, (os.cpu_count() or 1) - 1)


def _threshold(env: str, default: int) -> int:
    raw = os.environ.get(env, "").strip()
    try:
        return int(raw) if raw else default
    except ValueError:
        _logger.warning("ignoring %s=%r: not an integer", env, raw)
        return default


def min_artifacts() -> int:
    """Plan size from which the workers are used; smaller plans drop the pool."""
    return _threshold(MIN_ARTIFACTS_ENV, MIN_ARTIFACTS)


WAIT_ENV = "DRYV_ENGINE_PROJECTION_WAIT"


def _wait_for_workers() -> bool:
    """Testing and benchmarking: wait for the workers instead of projecting in-process until they are ready,
    so that even a small project goes through them."""
    return os.environ.get(WAIT_ENV, "").strip() not in ("", "0")


def plan_fingerprint(plan: GenerationPlan) -> str:
    digest = hashlib.sha256()
    for artifact in plan.artifacts:
        digest.update(artifact.identity.stable_id.encode())
        digest.update(b"\n")
    return digest.hexdigest()


# --- worker side -------------------------------------------------------------------------------------------

_state: tuple[EngineProject, GenerationPlan] | None = None
_init_error: str | None = None


def _worker_init(project: EngineProject) -> None:
    global _state, _init_error
    try:
        plan = plan_project(project)
        if not plan.success:
            raise RuntimeError("the project does not plan")
        _state = (project, plan)
    except Exception as exc:  # reported by _worker_ready, so the parent can fall back
        _init_error = f"{type(exc).__name__}: {exc}"


def _worker_ready() -> str:
    if _state is None:
        raise RuntimeError(_init_error or "worker not initialised")
    return plan_fingerprint(_state[1])


_requirement_sets: dict[
    tuple[tuple[str, ...], tuple[tuple[str, str], ...]], ContextRequirementSet
] = {}


def _requirements_from_wire(wire: _RequirementsWire) -> ContextRequirementSet:
    cached = _requirement_sets.get(wire)
    if cached is None:
        cached = ContextRequirementSet(
            exact=tuple(ExactContextRequirement(path=path) for path in wire[0]),
            subtree=tuple(
                SubtreeContextRequirement(path=path, reason=reason) for path, reason in wire[1]
            ),
        )
        _requirement_sets[wire] = cached
    return cached


def _worker_project(index: int, wire: _RequirementsWire) -> tuple[str, object, object, object]:
    if _state is None:
        raise RuntimeError(_init_error or "worker not initialised")
    project, plan = _state
    artifact = plan.artifacts[index]
    try:
        # What the parent did in `prepare`: the analysis requirements checked against the artifact's invocation.
        requirements = validate_requirements(
            _requirements_from_wire(wire), build_invocation_envelope(project, plan, artifact)
        )
        result = DemandDrivenContextProjector().project_with_evidence(
            project, plan, artifact, requirements
        )
    except ContextProjectionError as exc:
        return ("error", exc.code, str(exc), exc.path)
    result.context_digest()  # hashed here, off the parent's thread
    return ("ok", result, None, None)


def _worker_batch(
    items: list[tuple[int, _RequirementsWire]],
) -> list[tuple[str, object, object, object]]:
    return [_worker_project(index, wire) for index, wire in items]


# --- parent side -------------------------------------------------------------------------------------------

_RequirementsWire = tuple[tuple[str, ...], tuple[tuple[str, str], ...]]


def _requirements_to_wire(requirements: ContextRequirementSet) -> _RequirementsWire:
    return (
        tuple(item.path for item in requirements.exact),
        tuple((item.path, item.reason) for item in requirements.subtree),
    )


# Requirements are shared by the artifacts of a template, so each set is flattened once.
_wire_requirements = ObjectMemo(_requirements_to_wire)


@dataclass(slots=True)
class _Stats:
    projected: int = 0


class ProjectionPool:
    """A pool of projection workers for one generation. Create with `start`, use `project`, then `close`."""

    def __init__(self) -> None:
        self._executor: Executor | None = None
        self._spawned: asyncio.Future[list[concurrent.futures.Future[str]]] | None = None
        self._activation: asyncio.Task[bool] | None = None
        self._pending: list[
            tuple[int, _RequirementsWire, asyncio.Future[tuple[str, object, object, object] | None]]
        ] = []
        self._flush_handle: asyncio.TimerHandle | None = None
        self._batches: set[asyncio.Future[None]] = set()
        self.failed = False
        self.stats = _Stats()

    @classmethod
    def start(
        cls,
        project: EngineProject,
        workers: int,
        *,
        executor_factory: Callable[[EngineProject, int], Executor] | None = None,
    ) -> ProjectionPool:
        """Start the workers in the background; each plans the project again so the plans can be compared.

        Starting a worker writes the pickled project to its pipe and so waits until the new interpreter has
        booted (about 0.7 s each, one after the other), which is why it is not done on the event loop."""
        pool = cls()
        make = executor_factory or _spawn_executor

        def spawn() -> list[concurrent.futures.Future[str]]:
            executor = make(project, workers)
            pool._executor = executor
            return [executor.submit(_worker_ready) for _ in range(workers)]

        pool._spawned = asyncio.ensure_future(asyncio.to_thread(spawn))
        return pool

    def activate(self, plan: GenerationPlan) -> None:
        """Check, in the background, that every worker planned the same artifacts as the parent."""
        expected = plan_fingerprint(plan)

        async def check() -> bool:
            try:
                assert self._spawned is not None
                futures = await self._spawned
                fingerprints = await asyncio.wait_for(
                    asyncio.gather(*(asyncio.wrap_future(item) for item in futures)),
                    timeout=TASK_TIMEOUT_SECONDS,
                )
            except Exception as exc:
                self._fail(f"workers did not start: {type(exc).__name__}: {exc}")
                return False
            if any(item != expected for item in fingerprints):
                self._fail("a worker planned different artifacts than the parent")
                return False
            return True

        self._activation = asyncio.ensure_future(check())

    async def ready(self) -> bool:
        """Wait until the workers are checked and usable (tests and callers that can afford to wait)."""
        return self._activation is not None and not self.failed and await self._activation

    async def project(
        self, index: int, requirements: ContextRequirementSet
    ) -> ContextProjectionResult | None:
        """The projection, or None when the caller must project in-process (the pool is not usable).

        Requests are sent to the workers in batches: a process pool costs about as much per call in the parent
        as one projection costs, so single calls would cancel the gain."""
        if self.failed or self._activation is None:
            return None
        if not self._activation.done():
            if not _wait_for_workers():
                return None  # not ready yet: the caller projects in-process meanwhile
            await self._activation
        if not self._activation.result():
            return None
        loop = asyncio.get_running_loop()
        future: asyncio.Future[tuple[str, object, object, object] | None] = loop.create_future()
        self._pending.append((index, _wire_requirements(requirements), future))
        if len(self._pending) >= BATCH_SIZE:
            self._flush()
        elif self._flush_handle is None:
            self._flush_handle = loop.call_later(BATCH_DELAY_SECONDS, self._flush)
        outcome = await future
        if outcome is None:
            return None
        status, first, second, third = outcome
        if status == "error":
            error = ContextProjectionError(str(first), str(second))
            error.path = third if isinstance(third, str) else None
            raise error
        assert isinstance(first, ContextProjectionResult)
        self.stats.projected += 1
        return first

    def _flush(self) -> None:
        if self._flush_handle is not None:
            self._flush_handle.cancel()
            self._flush_handle = None
        batch, self._pending = self._pending, []
        if batch:
            task = asyncio.ensure_future(self._run_batch(batch))
            self._batches.add(task)
            task.add_done_callback(self._batches.discard)

    async def _run_batch(
        self,
        batch: list[
            tuple[int, _RequirementsWire, asyncio.Future[tuple[str, object, object, object] | None]]
        ],
    ) -> None:
        results: list[tuple[str, object, object, object]] | None = None
        if not self.failed and self._executor is not None:
            try:
                results = await asyncio.wait_for(
                    asyncio.get_running_loop().run_in_executor(
                        self._executor, _worker_batch, [(i, w) for i, w, _ in batch]
                    ),
                    timeout=TASK_TIMEOUT_SECONDS,
                )
            except asyncio.CancelledError:
                for _, _, future in batch:
                    future.cancel()
                raise
            except Exception as exc:
                self._fail(f"{type(exc).__name__}: {exc}")
        for position, (_, _, future) in enumerate(batch):
            if not future.done():
                future.set_result(None if results is None else results[position])

    def _fail(self, reason: str) -> None:
        if not self.failed:
            self.failed = True
            _logger.warning(
                "context projection workers failed (%s); projecting in the Engine process instead",
                reason,
                extra={"scope": "Generate"},
            )
            self._terminate()

    def _terminate(self) -> None:
        if self._executor is None:
            return
        processes = getattr(self._executor, "_processes", None) or {}
        self._executor.shutdown(wait=False, cancel_futures=True)
        for process in list(processes.values()):
            with contextlib.suppress(Exception):  # the process may already be gone
                process.terminate()

    def close(self) -> None:
        if self.failed:
            return
        self.failed = True
        if self._executor is not None:
            self._executor.shutdown(wait=False, cancel_futures=True)
        elif self._spawned is not None:
            # Still starting: stop the workers once they exist.
            self._spawned.add_done_callback(lambda _done: self._terminate_after_spawn())

    def _terminate_after_spawn(self) -> None:
        self._terminate()


def _spawn_executor(project: EngineProject, workers: int) -> Executor:
    return ProcessPoolExecutor(
        max_workers=workers,
        mp_context=multiprocessing.get_context("spawn"),
        initializer=_worker_init,
        initargs=(project,),
    )
