"""Guards on how often counted work runs during one generation.

The counts do not depend on the speed of the machine. The limits below are today's counts for the sample
project, not a target: lower them when a change removes repeated work (the Runtime IR is still validated into
models four times per generation), and a rise fails the test.
"""

from __future__ import annotations

import asyncio

from dryv.engine.contracts.engine import GenerateRequest
from dryv.engine.runtime import create_engine
from dryv.engine.work_counters import count, current_counts, work_counted
from tests.integration.test_runtime_engine import _FakeRenderer, _project

_IR_VALIDATE_LIMIT = 4
_RESOURCE_READ_LIMIT = 14
_DIGEST_LIMIT = 30


def test_count_does_nothing_outside_a_scope() -> None:
    count("outside")
    assert current_counts() == {}


def test_scopes_count_separately_and_reach_worker_threads() -> None:
    async def run() -> tuple[dict[str, int], dict[str, int]]:
        with work_counted() as outer:
            count("a")
            await asyncio.to_thread(count, "a", 2)
            with work_counted() as inner:
                count("b")
            return outer.snapshot(), inner.snapshot()

    outer, inner = asyncio.run(run())
    assert outer == {"a": 3}
    assert inner == {"b": 1}


def test_generation_trace_reports_counted_work_within_limits() -> None:
    result = asyncio.run(
        create_engine(_FakeRenderer()).generate(
            GenerateRequest(request_id="work-counts", project=_project())
        )
    )

    assert result.success is True and result.trace is not None
    work = {
        metric.name.removeprefix("work."): metric.value
        for metric in result.trace.metrics
        if metric.name.startswith("work.")
    }
    assert 1 <= work["document.ir_validate"] <= _IR_VALIDATE_LIMIT
    assert 1 <= work["resource.read"] <= _RESOURCE_READ_LIMIT
    assert 1 <= work["digest.compute"] <= _DIGEST_LIMIT
