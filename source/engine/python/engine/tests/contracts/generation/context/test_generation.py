from __future__ import annotations

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.generation.context import (
    FileContext,
    GeneratedArtifactReferenceContext,
    GeneratedDependencyContext,
    HttpPathContext,
    PackInputsContext,
    SchemaContext,
)


def test_file_symbol_is_separate_from_semantic_name() -> None:
    assert "symbol" in FileContext.model_fields
    assert "symbols" in FileContext.model_fields
    assert "symbol" not in SchemaContext.model_fields
    assert "symbols" not in SchemaContext.model_fields


def test_file_dependencies_not_imports() -> None:
    assert "dependencies" in FileContext.model_fields
    assert "exports" in FileContext.model_fields
    assert "imports" not in FileContext.model_fields


def test_pack_inputs_accept_only_finite_pack_input_value_types() -> None:
    inputs = PackInputsContext.model_validate(
        {
            "package_name": "demo",
            "strict": True,
            "retries": 3,
            "targets": ["web", "mobile"],
        }
    )

    assert list(inputs.root) == ["package_name", "retries", "strict", "targets"]

    with pytest.raises(ValidationError):
        PackInputsContext.model_validate({"bad": {"nested": "value"}})


def test_export_and_dependency_contexts_reuse_generated_artifact_reference() -> None:
    assert issubclass(GeneratedDependencyContext, GeneratedArtifactReferenceContext)
    assert "target" in GeneratedDependencyContext.model_fields
    assert "target" not in GeneratedArtifactReferenceContext.model_fields


def test_http_path_context_exposes_effective_path() -> None:
    assert "local" in HttpPathContext.model_fields
    assert "effective" in HttpPathContext.model_fields
    assert "segments" in HttpPathContext.model_fields
