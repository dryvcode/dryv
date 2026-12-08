from __future__ import annotations

import pytest

from dryv.engine.contracts.engine import EngineProject, TextFile, VirtualWorkspace
from dryv.engine.contracts.generation.usage import DryvUsage, IRSource
from dryv.engine.contracts.semantic import DryvIR, Info
from dryv.engine.modules.authoring import (
    AuthoringMaterializationError,
    materialize_authored_project,
)
from dryv.engine.modules.semantic.loading import load_project_entrypoint, load_workspace_document


def _project() -> EngineProject:
    return EngineProject(
        workspace=VirtualWorkspace(
            files=[
                TextFile(
                    path="dryv.yaml",
                    content="""version: dryv/v1alpha1
sources:
  authoring:
    model: { type: python, path: dryv/contracts, entrypoint: main.py }
  packs:
    local: { path: packs }
destinations:
  generated: { path: src/generated }
authoring:
  source: { $ref: '#/sources/authoring/model' }
packs:
  types:
    source:
      $ref: '#/sources/packs/local'
      path: types
    destination: { $ref: '#/destinations/generated' }
""",
                ),
                TextFile(path="dryv/contracts/main.py", content="app = None\n"),
            ]
        )
    )


def _ir() -> DryvIR:
    return DryvIR(
        version="dryv.ir/v1alpha1",
        key="users",
        info=Info(title="Users", version="1.0.0"),
    )


def test_materialize_authored_project_creates_ir_backed_virtual_project() -> None:
    project = _project()

    resolved = materialize_authored_project(
        project,
        _ir(),
        runtime_path=".dryv/runtime/build-1.ir.json",
    )

    original_usage = load_project_entrypoint(project)
    assert isinstance(original_usage, DryvUsage)
    assert original_usage.authoring_source.type == "python"

    resolved_usage = load_project_entrypoint(resolved)
    assert isinstance(resolved_usage, DryvUsage)
    assert isinstance(resolved_usage.authoring_source, IRSource)
    assert resolved_usage.authoring_source.path == ".dryv/runtime/build-1.ir.json"
    assert resolved_usage.packs == original_usage.packs

    runtime_ir = load_workspace_document(resolved.workspace, resolved_usage.authoring_source.path)
    assert runtime_ir == _ir()


def test_materialize_authored_project_rejects_runtime_path_collision() -> None:
    project = _project()
    colliding = EngineProject(
        workspace=VirtualWorkspace(
            files=[
                *project.workspace.files,
                TextFile(path="runtime.json", content="existing"),
            ]
        )
    )

    with pytest.raises(AuthoringMaterializationError, match="collides"):
        materialize_authored_project(
            colliding,
            _ir(),
            runtime_path="runtime.json",
        )


def _two_source_project() -> EngineProject:
    return EngineProject(
        workspace=VirtualWorkspace(
            files=[
                TextFile(
                    path="dryv.yaml",
                    content="""version: dryv/v1alpha1
sources:
  authoring:
    model: { type: python, path: dryv/contracts, entrypoint: main.py }
    database: { type: python, path: dryv/contracts, entrypoint: database.py }
  packs:
    local: { path: packs }
destinations:
  generated: { path: src/generated }
authoring:
  source: { $ref: '#/sources/authoring/model' }
packs:
  types:
    source:
      $ref: '#/sources/packs/local'
      path: types
    destination: { $ref: '#/destinations/generated' }
    authoring: { $ref: '#/sources/authoring/database' }
""",
                ),
                TextFile(path="dryv/contracts/main.py", content="app = None\n"),
                TextFile(path="dryv/contracts/database.py", content="db = None\n"),
            ]
        )
    )


def test_materialize_named_authoring_source_leaves_other_sources_authored() -> None:
    resolved = materialize_authored_project(
        _two_source_project(),
        _ir(),
        runtime_path=".dryv/runtime/database.ir.json",
        source_name="database",
    )

    resolved_usage = load_project_entrypoint(resolved)
    assert isinstance(resolved_usage, DryvUsage)
    database = resolved_usage.sources.authoring["database"]
    assert isinstance(database, IRSource)
    assert database.path == ".dryv/runtime/database.ir.json"
    # The project-level activation source stays authored until its own build.
    assert resolved_usage.sources.authoring["model"].type == "python"


def test_materialize_rejects_undeclared_source_name() -> None:
    with pytest.raises(AuthoringMaterializationError, match="'missing' is not declared"):
        materialize_authored_project(
            _two_source_project(),
            _ir(),
            runtime_path=".dryv/runtime/missing.ir.json",
            source_name="missing",
        )
