"""Context projection in worker processes: same results as in-process, and a safe fallback.

The in-process executor below runs worker functions in the test process, which exercises the batching, ordering
and failure handling without starting interpreters; one test starts real workers."""

from __future__ import annotations

import asyncio
from concurrent.futures import BrokenExecutor, Executor, Future
from typing import Any

import pytest

from dryv.engine.contracts.engine import EngineProject
from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    ExactContextRequirement,
)
from dryv.engine.modules.generation.context.projection import DemandDrivenContextProjector
from dryv.engine.modules.generation.planning import GenerationPlan, plan_project
from dryv.engine.modules.generation.projection_pool import (
    ProjectionPool,
    _worker_init,
    configured_workers,
    plan_fingerprint,
    suggested_workers,
)
from dryv.engine.modules.generation.templates.paths import validate_requirements
from dryv.engine.modules.generation.templates.preparation import build_invocation_envelope
from tests.modules.generation.planning.support import project_from_documents
from tests.support.paths import EXAMPLES_ROOT

_PATHS = (
    "operation.facets.rpc.method",
    "operation.emissions[].event.name.raw",
    "operation.emissions[].payload.schema.name.raw",
    "file.path.workspace",
    "file.symbol",
)


def _project() -> tuple[EngineProject, GenerationPlan]:
    root = EXAMPLES_ROOT / "projects" / "rpc-daemon"
    from dryv.engine.contracts.engine import TextFile

    project = project_from_documents(
        ir=(root / "dryv.ir.yaml").read_text(),
        manifests={"rpc-methods": (root / "packs/rpc-methods/dryv.pack.yaml").read_text()},
        resources=(
            TextFile(
                path="packs/rpc-methods/templates/{method}/$(subject.name.kebab).txt.j2",
                content="m",
            ),
        ),
    )
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    return project, plan


def _requirements() -> ContextRequirementSet:
    return ContextRequirementSet(
        exact=tuple(ExactContextRequirement(path=p) for p in sorted(_PATHS))
    )


class _InProcessExecutor(Executor):
    """Runs submitted functions immediately in this process, after initialising worker state like a worker."""

    def __init__(self, project: EngineProject, *, fail_after: int | None = None) -> None:
        _worker_init(project)
        self.calls = 0
        self._fail_after = fail_after

    def submit(self, fn: Any, /, *args: Any, **kwargs: Any) -> Future[Any]:
        future: Future[Any] = Future()
        self.calls += 1
        if self._fail_after is not None and self.calls > self._fail_after:
            future.set_exception(BrokenExecutor("a worker died"))
        else:
            future.set_result(fn(*args, **kwargs))
        return future


def _in_process(project: EngineProject, plan: GenerationPlan, index: int) -> Any:
    artifact = plan.artifacts[index]
    requirements = validate_requirements(
        _requirements(), build_invocation_envelope(project, plan, artifact)
    )
    return DemandDrivenContextProjector().project_with_evidence(
        project, plan, artifact, requirements
    )


def _same(first: Any, second: Any) -> bool:
    return bool(
        first.context.root == second.context.root
        and first.requested_paths == second.requested_paths
        and first.materialized_paths == second.materialized_paths
        and first.omitted_roots == second.omitted_roots
        and first.evidence == second.evidence
        and first.context_digest() == second.context_digest()
    )


def test_pool_results_equal_in_process_results_in_any_order() -> None:
    project, plan = _project()

    async def scenario() -> list[Any]:
        pool = ProjectionPool.start(
            project, 2, executor_factory=lambda p, _n: _InProcessExecutor(p)
        )
        pool.activate(plan)
        await pool.ready()
        order = list(reversed(range(len(plan.artifacts))))
        results = await asyncio.gather(*(pool.project(i, _requirements()) for i in order))
        pool.close()
        return [results[order.index(i)] for i in range(len(plan.artifacts))]

    pooled = asyncio.run(scenario())
    assert len(pooled) == len(plan.artifacts) >= 2
    for index, result in enumerate(pooled):
        assert result is not None
        assert _same(result, _in_process(project, plan, index))


def test_a_worker_failure_falls_back_to_in_process_once_and_warns(
    caplog: pytest.LogCaptureFixture,
) -> None:
    project, plan = _project()

    async def scenario() -> list[Any]:
        # The readiness calls succeed, the first projection batch fails.
        pool = ProjectionPool.start(
            project, 2, executor_factory=lambda p, n: _InProcessExecutor(p, fail_after=n)
        )
        pool.activate(plan)
        await pool.ready()
        results = [await pool.project(i, _requirements()) for i in range(len(plan.artifacts))]
        assert pool.failed
        return results

    with caplog.at_level("WARNING", logger="dryv.projection_pool"):
        results = asyncio.run(scenario())
    assert results == [None] * len(plan.artifacts)  # the caller projects in-process
    assert sum("workers failed" in record.message for record in caplog.records) == 1


def test_workers_that_planned_something_else_are_not_used(caplog: pytest.LogCaptureFixture) -> None:
    project, plan = _project()
    other = GenerationPlan(artifacts=plan.artifacts[:-1])
    assert plan_fingerprint(other) != plan_fingerprint(plan)

    async def scenario() -> Any:
        pool = ProjectionPool.start(
            project, 2, executor_factory=lambda p, _n: _InProcessExecutor(p)
        )
        pool.activate(other)
        await pool.ready()
        return await pool.project(0, _requirements())

    with caplog.at_level("WARNING", logger="dryv.projection_pool"):
        assert asyncio.run(scenario()) is None
    assert any("different artifacts" in record.message for record in caplog.records)


def test_real_worker_processes_give_the_same_contexts() -> None:
    project, plan = _project()

    async def scenario() -> list[Any]:
        pool = ProjectionPool.start(project, 1)  # one real interpreter keeps the test short
        pool.activate(plan)
        await pool.ready()
        results = await asyncio.gather(
            *(pool.project(i, _requirements()) for i in range(len(plan.artifacts)))
        )
        failed = pool.failed
        pool.close()
        assert not failed
        return list(results)

    for index, result in enumerate(asyncio.run(scenario())):
        assert result is not None
        assert _same(result, _in_process(project, plan, index))


def test_worker_count_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DRYV_ENGINE_PROJECTION_WORKERS", raising=False)
    assert configured_workers() == 0  # off unless asked for
    monkeypatch.setattr("os.cpu_count", lambda: 8)
    assert suggested_workers() == 4
    monkeypatch.setattr("os.cpu_count", lambda: 3)
    assert suggested_workers() == 2
    monkeypatch.setenv("DRYV_ENGINE_PROJECTION_WORKERS", "6")
    assert configured_workers() == 6
    assert configured_workers(3) == 3  # an explicit setting beats the environment
    monkeypatch.setenv("DRYV_ENGINE_PROJECTION_WORKERS", "1")
    assert configured_workers() == 0
    assert configured_workers(0) == 0


def test_projection_waits_for_nothing_until_the_workers_are_ready() -> None:
    project, plan = _project()

    async def scenario() -> tuple[Any, Any]:
        pool = ProjectionPool.start(
            project, 2, executor_factory=lambda p, _n: _InProcessExecutor(p)
        )
        pool.activate(plan)
        early = await pool.project(0, _requirements())  # activation has not run yet
        await pool.ready()
        late = await pool.project(0, _requirements())
        pool.close()
        return early, late

    early, late = asyncio.run(scenario())
    assert early is None  # the caller projects in-process meanwhile
    assert late is not None
