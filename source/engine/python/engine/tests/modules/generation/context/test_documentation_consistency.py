from __future__ import annotations

import asyncio
import re
from typing import get_args

import pytest
import yaml

from dryv.engine.contracts.engine import ValidateRequest
from dryv.engine.contracts.generation.context.workflow import WorkflowStepContext
from dryv.engine.contracts.generation.packs import DryvPack
from dryv.engine.contracts.generation.usage import DryvUsage
from dryv.engine.runtime import create_engine
from tests.support.paths import REPOSITORY_ROOT


def _read(relative: str) -> str:
    return (REPOSITORY_ROOT / relative).read_text(encoding="utf-8")


def test_event_payload_documentation_uses_semantic_value_context() -> None:
    document = _read("docs/documentation/reference/context/event.md")

    assert "event.payload" in document
    assert "SemanticValueContext\\|null" in document
    assert "SemanticLinkContext\\|null` | Property/schema payload." not in document


def test_schema_feature_documentation_is_singular() -> None:
    document = _read("docs/documentation/reference/context/schema.md")

    assert "schema.feature" in document
    assert "SemanticLinkContext\\|null" in document
    assert "schema.feature` | `SemanticLinkContext[]" not in document


def test_failure_payload_documentation_keeps_type_context_exception() -> None:
    shared = _read("docs/documentation/reference/context/shared/README.md")
    failure = _read("docs/documentation/reference/context/failure.md")

    assert "Failure payloads intentionally use `TypeContext`." in shared
    assert "failure.payload" in failure
    assert "TypeContext\\|null" in failure


def test_pack_reference_complete_manifest_uses_the_runtime_contract() -> None:
    document = _read("docs/documentation/reference/packs/manifest.md")
    manifest = next(
        block
        for block in re.findall(r"```yaml\n(.*?)\n```", document, re.DOTALL)
        if block.startswith("version: dryv.pack/v1alpha1")
    )
    pack = DryvPack.model_validate(yaml.safe_load(manifest))
    assert pack.plugins[0].name == "jinja"


@pytest.mark.parametrize("pack", ["backend", "web"])
def test_current_public_pack_examples_parse_with_runtime_contracts(pack: str) -> None:
    DryvPack.model_validate(yaml.safe_load(_read(f"examples/packs/{pack}/dryv.pack.yaml")))


@pytest.mark.parametrize("project", ["todo", "store"])
def test_current_public_usage_examples_parse_with_runtime_contracts(project: str) -> None:
    DryvUsage.model_validate(yaml.safe_load(_read(f"examples/{project}/dryv.yaml")))


def test_workflow_reference_documents_every_context_step_kind() -> None:
    expected = set(get_args(WorkflowStepContext.model_fields["kind"].annotation))
    context = _read("docs/documentation/reference/context/workflow.md")
    row = next(line for line in context.splitlines() if "`workflow.steps[].kind`" in line)
    documented = next(cell for cell in row.split(" | ") if "operation\\|workflow" in cell)
    assert set(documented.strip().strip("`").split("\\|")) == expected
    ir = _read("docs/documentation/reference/ir/workflows.md")
    section = ir.split("## Step kinds\n", 1)[1].split("\n## ", 1)[0]
    assert set(re.findall(r"^- `([^`]+)` —", section, re.MULTILINE)) == expected


def test_api_reference_request_is_semantically_valid() -> None:
    document = _read("docs/documentation/reference/engine/api.md")
    section = document.split("## Validate\n", 1)[1].split("\n## ", 1)[0]
    request_json = re.findall(r"```json\n(.*?)\n```", section, re.DOTALL)[0]
    request = ValidateRequest.model_validate_json(request_json)
    result = asyncio.run(create_engine().validate(request))
    assert result.valid
    assert result.diagnostics == []
