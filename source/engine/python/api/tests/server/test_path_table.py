"""With the `path_table` option a trace sends each path once; expanding the table gives back the plain trace."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from dryv.engine.contracts.engine import GenerationEvidence, GenerationTrace
from dryv.engine.contracts.engine.tracing import ArtifactGenerationTrace, ContextValueTrace

from dryv.api.contracts.api import GenerationCompleted
from dryv.api.server.protocol import encode_generation_event_async


def _artifact(number: int) -> ArtifactGenerationTrace:
    return ArtifactGenerationTrace(
        artifact=f"artifact-{number}",
        path=f"out/file-{number}.ts",
        requested_paths=["schema.name", "schema.properties", f"extra.{number % 3}"],
        materialized_paths=["schema.name", "schema.properties"],
        unmaterialized_paths=[f"extra.{number % 3}"],
        context=[
            ContextValueTrace(
                path="schema.name",
                provider="semantic",
                provenance="semantic",
            ),
            ContextValueTrace(
                path="schema.properties",
                provider="semantic",
                provenance="semantic",
            ),
        ],
    )


def _event() -> GenerationCompleted:
    trace = GenerationTrace(artifacts=[_artifact(number) for number in range(250)])
    return GenerationCompleted(
        "r1", trace=trace, evidence=GenerationEvidence(trace=trace, artifacts=[])
    )


def _expand(trace: dict[str, Any]) -> dict[str, Any]:
    table: list[str] = trace.pop("paths")
    for artifact in trace["artifacts"]:
        for key in ("requestedPaths", "materializedPaths", "unmaterializedPaths"):
            artifact[key] = [table[index] for index in artifact[key]]
        for entry in artifact["context"]:
            entry["path"] = table[entry["path"]]
    return trace


def test_the_path_table_expands_to_the_plain_trace() -> None:
    event = _event()
    plain = json.loads(asyncio.run(encode_generation_event_async(event)))
    compact = json.loads(asyncio.run(encode_generation_event_async(event, path_table=True)))
    assert compact["trace"]["paths"] == [
        "schema.name",
        "schema.properties",
        "extra.0",
        "extra.1",
        "extra.2",
    ]
    assert _expand(compact["trace"]) == plain["trace"]
    assert _expand(compact["evidence"]["trace"]) == plain["evidence"]["trace"]


def test_the_path_table_makes_the_trace_smaller_and_is_off_by_default() -> None:
    event = _event()
    plain = asyncio.run(encode_generation_event_async(event))
    compact = asyncio.run(encode_generation_event_async(event, path_table=True))
    assert "paths" not in json.loads(plain)["trace"]
    assert len(compact) < len(plain) * 0.8
    omitted = json.loads(
        asyncio.run(
            encode_generation_event_async(event, omit_completion_trace=True, path_table=True)
        )
    )
    assert omitted["trace"] is None
    assert "paths" in omitted["evidence"]["trace"]
