"""The completion event carries the same trace twice; it is encoded once and spliced in, with the same result."""

from __future__ import annotations

import json

from dryv.contracts.engine import GenerationEvidence, GenerationTrace
from dryv.contracts.engine.tracing import GenerationMetric

from dryv_api.contracts.api import GenerationCompleted
from dryv_api.server.protocol.encoding import _encode, encode_generation_event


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
