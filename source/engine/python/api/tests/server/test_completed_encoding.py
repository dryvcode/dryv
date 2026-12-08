"""The completion event carries the same trace twice; it is encoded once and spliced in, with the same result."""

from __future__ import annotations

import json

from dryv.engine.contracts.engine import GenerationEvidence, GenerationTrace
from dryv.engine.contracts.engine.tracing import GenerationMetric

from dryv.api.contracts.api import GenerationCompleted
from dryv.api.server.protocol.encoding import _encode, encode_generation_event


def _trace(value: int) -> GenerationTrace:
    return GenerationTrace(
        metrics=[GenerationMetric(name="stage.render", value=value, unit="milliseconds")]
    )


def test_a_shared_trace_is_encoded_once_and_matches_the_plain_encoding() -> None:
    trace = _trace(7)
    event = GenerationCompleted(
        "r1", trace=trace, evidence=GenerationEvidence(trace=trace, artifacts=[])
    )
    wire = trace.model_dump(mode="json", by_alias=True)
    expected = _encode(
        {
            "api_version": "dryv.api/v1alpha1",
            "request_id": "r1",
            "type": "generation.completed",
            "trace": wire,
            "evidence": {"version": event.evidence.version, "trace": wire, "artifacts": []},  # type: ignore[union-attr]
            "changeAnalysis": None,
        }
    )
    assert encode_generation_event(event) == expected


def test_distinct_traces_are_not_merged() -> None:
    event = GenerationCompleted(
        "r1",
        trace=_trace(1),
        evidence=GenerationEvidence(trace=_trace(2), artifacts=[]),
    )
    decoded = json.loads(encode_generation_event(event))
    assert decoded["trace"]["metrics"][0]["value"] == 1
    assert decoded["evidence"]["trace"]["metrics"][0]["value"] == 2


def test_the_chunked_completion_encoding_matches_the_plain_one() -> None:
    import asyncio

    from dryv.api.server.protocol import encode_generation_event_async

    trace = _trace(7)
    shared = GenerationCompleted(
        "r1", trace=trace, evidence=GenerationEvidence(trace=trace, artifacts=[])
    )
    distinct = GenerationCompleted(
        "r1", trace=_trace(1), evidence=GenerationEvidence(trace=_trace(2), artifacts=[])
    )
    many = GenerationTrace(
        metrics=[GenerationMetric(name=f"m{i}", value=i, unit="count") for i in range(250)]
    )
    sliced = GenerationCompleted(
        "r1", trace=many, evidence=GenerationEvidence(trace=many, artifacts=[])
    )
    bare = GenerationCompleted("r1")
    for event in (shared, distinct, sliced, bare):
        assert asyncio.run(encode_generation_event_async(event)) == encode_generation_event(event)


def test_a_client_can_ask_for_the_completion_trace_only_once() -> None:
    import asyncio

    from dryv.api.server.protocol import encode_generation_event_async

    trace = _trace(7)
    event = GenerationCompleted(
        "r1", trace=trace, evidence=GenerationEvidence(trace=trace, artifacts=[])
    )
    full = json.loads(encode_generation_event(event))
    compact = json.loads(
        asyncio.run(encode_generation_event_async(event, omit_completion_trace=True))
    )
    assert compact["trace"] is None
    assert compact["evidence"] == full["evidence"]
    assert {key: value for key, value in compact.items() if key != "trace"} == {
        key: value for key, value in full.items() if key != "trace"
    }
    # Without evidence there is nothing to point to, so the trace stays.
    bare = GenerationCompleted("r1", trace=trace)
    kept = json.loads(asyncio.run(encode_generation_event_async(bare, omit_completion_trace=True)))
    assert kept["trace"] == full["trace"]


def test_generation_start_accepts_the_completion_option_and_rejects_unknown_ones() -> None:
    import pytest
    from dryv.engine.contracts.engine import (
        EngineProject,
        GenerateRequest,
        TextFile,
        VirtualWorkspace,
    )

    from dryv.api.server.protocol import parse_generation_start_text

    request = GenerateRequest(
        request_id="r",
        project=EngineProject(
            workspace=VirtualWorkspace(files=[TextFile(path="dryv.yaml", content="x")])
        ),
    ).model_dump(mode="json")

    def start(options: object) -> str:
        message: dict[str, object] = {
            "type": "generation.start",
            "api_version": "dryv.api/v1alpha1",
            "request": request,
        }
        if options is not None:
            message["options"] = options
        return json.dumps(message)

    assert parse_generation_start_text(start(None)).omit_completion_trace is True
    assert parse_generation_start_text(start({})).omit_completion_trace is True
    assert parse_generation_start_text(start({"omit_completion_trace": True})).omit_completion_trace
    assert (
        parse_generation_start_text(start({"omit_completion_trace": False})).omit_completion_trace
        is False
    )
    with pytest.raises(ValueError):
        parse_generation_start_text(start({"other": 1}))
    with pytest.raises(ValueError):
        parse_generation_start_text(start({"omit_completion_trace": "yes"}))
