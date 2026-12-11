from __future__ import annotations

from dryv.engine.contracts.engine import AuthorDeveloperRequest
from dryv.engine.modules.authoring import (
    evaluate_author_developer_ir,
    validate_author_developer,
)
from dryv.engine.resources.canonical_ir import load_canonical_ir_scenario

_MANIFEST = """kind: dryv.author
manifestVersion: 1
id: dryv.example
version: 0.0.1
language:
  id: example
  extensions: [.example]
author:
  ecosystem: npm
  package: "@dryvcode/example-author"
  versions:
    supported: ">=0.1.0,<0.2"
compiler:
  ecosystem: npm
  package: "@dryvcode/example-compiler"
  version: 0.0.1
  executable: dryv-example
  authorCompatibility: ">=0.1.0,<0.2"
protocol:
  name: dryv-authoring
  versions: [dryv.authoring/v1alpha1]
runtimeIR:
  emits: [dryv.ir/v1alpha1]
execution:
  transport: stdio
  framing: jsonl
projectRuntime:
  required: true
  discovery: compiler
capabilities:
  streaming: true
  batching: true
  sourceLocations: true
"""


def test_author_manifest_validation_returns_execution_facts() -> None:
    result = validate_author_developer(
        AuthorDeveloperRequest(request_id="author-dev-1", manifest=_MANIFEST)
    )

    assert result.valid is True
    assert result.author_id == "dryv.example"
    assert result.version == "0.0.1"
    assert result.manifest_version == 1
    assert result.language == "example"
    assert result.language_extensions == [".example"]
    assert result.author_package == "@dryvcode/example-author"
    assert result.compiler_package == "@dryvcode/example-compiler"
    assert result.compiler_executable == "dryv-example"
    assert result.authoring_protocol_versions == ["dryv.authoring/v1alpha1"]
    assert result.runtime_ir_versions == ["dryv.ir/v1alpha1"]
    assert result.execution_transport == "stdio"
    assert result.execution_framing == "jsonl"
    assert result.project_runtime_required is True
    assert result.project_runtime_discovery == "compiler"
    assert result.streaming is True
    assert result.batching is True
    assert result.source_locations is True


def test_author_conformance_uses_engine_owned_canonical_semantics() -> None:
    scenario = load_canonical_ir_scenario("complete")

    result = evaluate_author_developer_ir(
        "author-test-1",
        scenario.ir,
        scenario="complete",
    )

    assert result.valid is True
    assert result.expected_digest == result.actual_digest


def test_author_conformance_reports_semantic_mismatch() -> None:
    scenario = load_canonical_ir_scenario("complete")
    changed = scenario.ir.model_copy(update={"key": "different"})

    result = evaluate_author_developer_ir(
        "author-test-2",
        changed,
        scenario="complete",
    )

    assert result.valid is False
    assert any(item.code == "author.conformance.semantic_mismatch" for item in result.diagnostics)
