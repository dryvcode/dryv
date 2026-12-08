"""Change analysis does not read the context paths of the previous trace.

A client may send the previous trace back without each artifact's requested, materialized and unmaterialized
paths, and without context values that carry no semantic references (the starter CLI does, which removes most of
a large trace from the request). The analysis must give the same answer.
"""

from __future__ import annotations

import asyncio

from dryv.engine.contracts.engine import GenerateRequest, GenerationResult, GenerationTrace
from dryv.engine.modules.generation.change_analysis import analyze_generation_change
from dryv.engine.runtime import create_engine
from tests.integration.test_runtime_engine import _FakeRenderer, _project, _trace


def _slim(trace: GenerationTrace) -> GenerationTrace:
    return trace.model_copy(
        update={
            "artifacts": [
                artifact.model_copy(
                    update={
                        "requested_paths": [],
                        "materialized_paths": [],
                        "unmaterialized_paths": [],
                        "context": [value for value in artifact.context if value.semantic_refs],
                    }
                )
                for artifact in trace.artifacts
            ]
        }
    )


_DEFAULT_TEMPLATE = "class {{ schema.name.pascal }}:\n    pass\n"


def _generate(
    request_id: str, *, schema_name: str = "User", template_content: str = _DEFAULT_TEMPLATE
) -> GenerationResult:
    return asyncio.run(
        create_engine(_FakeRenderer(expected_name=schema_name)).generate(
            GenerateRequest(
                request_id=request_id,
                project=_project(schema_name=schema_name, template_content=template_content),
            )
        )
    )


def test_a_slim_previous_trace_gives_the_same_analysis_for_a_semantic_change() -> None:
    previous = _trace(_generate("slim-a", schema_name="User"))
    current = _trace(_generate("slim-b", schema_name="Admin"))

    assert any(artifact.requested_paths for artifact in previous.artifacts)
    slim = _slim(previous)
    assert not any(artifact.requested_paths for artifact in slim.artifacts)
    assert analyze_generation_change(slim, current) == analyze_generation_change(previous, current)
    assert analyze_generation_change(previous, current).causes


def test_a_slim_previous_trace_gives_the_same_analysis_for_a_template_change() -> None:
    previous = _trace(_generate("slim-c"))
    current = _trace(_generate("slim-d", template_content="# changed\n{{ schema.name.pascal }}\n"))

    assert analyze_generation_change(_slim(previous), current) == analyze_generation_change(
        previous, current
    )
