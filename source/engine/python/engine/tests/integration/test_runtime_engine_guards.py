from __future__ import annotations

import asyncio

from dryv.engine.contracts.engine import (
    EngineProject,
    GenerateRequest,
    PlanRequest,
    TextFile,
    VirtualFile,
    VirtualWorkspace,
)
from dryv.engine.runtime import create_engine
from tests.integration.test_runtime_engine import _FakeRenderer, _project

_INVALID_IR = """version: dryv.ir/v1alpha1
key: invalid
info:
  title: Invalid
  version: '1'
properties:
  generics:
    Broken:
      group:
        $ref: '#/groups/default'
      kind: definition
      parameters:
        - name: X
      value:
        kind: parameter
        name: T
schemas:
  User:
    group:
      $ref: '#/groups/default'
groups:
  default:
    description: Default owning group
"""


def _semantically_invalid_project() -> EngineProject:
    source = _project()
    files: list[VirtualFile] = []
    for file in source.workspace.files:
        if file.path == "dryv.ir.yaml":
            files.append(TextFile(path=file.path, content=_INVALID_IR))
        else:
            files.append(file)
    return EngineProject(
        entrypoint=source.entrypoint,
        workspace=VirtualWorkspace(files=files),
    )


def test_plan_rejects_semantically_invalid_runtime_ir() -> None:
    result = asyncio.run(
        create_engine().plan(
            PlanRequest(request_id="plan-invalid-ir", project=_semantically_invalid_project())
        )
    )

    assert result.success is False
    assert result.artifacts == []
    assert any(item.code == "ir.type.unbound_parameter" for item in result.diagnostics)
    assert all(item.source == "runtime" for item in result.diagnostics)


def test_generate_rejects_invalid_runtime_ir_before_rendering() -> None:
    renderer = _FakeRenderer()
    result = asyncio.run(
        create_engine(renderer).generate(
            GenerateRequest(
                request_id="generate-invalid-ir",
                project=_semantically_invalid_project(),
            )
        )
    )

    assert result.success is False
    assert result.artifacts == []
    assert any(item.code == "ir.type.unbound_parameter" for item in result.diagnostics)
    assert renderer.requests == []
