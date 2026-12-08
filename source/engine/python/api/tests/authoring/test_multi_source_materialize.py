from __future__ import annotations

from collections.abc import Mapping

from dryv.engine.contracts.engine import EngineProject, TextFile, VirtualWorkspace
from dryv.engine.contracts.generation.usage import DryvUsage, IRSource
from dryv.engine.contracts.semantic import DryvIR, Info
from dryv.engine.modules.semantic.loading import load_project_entrypoint

from dryv.api.authoring import RuntimeAuthoringIngestionAdapter

_USAGE = """version: dryv/v1alpha1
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
  db:
    source:
      $ref: '#/sources/packs/local'
      path: db
    destination: { $ref: '#/destinations/generated' }
    authoring: { $ref: '#/sources/authoring/database' }
"""


class _StubAdapter(RuntimeAuthoringIngestionAdapter):
    """Adapter whose completed documents are supplied directly, keyed by build id."""

    def __init__(self, documents: Mapping[str, DryvIR]) -> None:
        super().__init__()
        self._documents = dict(documents)

    def document(self, session_id: str, build_id: str) -> DryvIR:
        del session_id
        return self._documents[build_id]

    def take_document(self, session_id: str, build_id: str) -> DryvIR:
        del session_id
        return self._documents.pop(build_id)


def _ir(key: str) -> DryvIR:
    return DryvIR(version="dryv.ir/v1alpha1", key=key, info=Info(title=key, version="1.0.0"))


def _project() -> EngineProject:
    return EngineProject(
        workspace=VirtualWorkspace(
            files=[
                TextFile(path="dryv.yaml", content=_USAGE),
                TextFile(path="dryv/contracts/main.py", content="app = None\n"),
                TextFile(path="dryv/contracts/database.py", content="db = None\n"),
            ]
        )
    )


def test_source_builds_materialize_into_their_named_sources() -> None:
    adapter = _StubAdapter({"build-1": _ir("model"), "build-2": _ir("database")})

    project = adapter.materialize_builds(
        _project(), "session-1", "build-1", source_builds={"database": "build-2"}
    )

    usage = load_project_entrypoint(project)
    assert isinstance(usage, DryvUsage)
    model = usage.sources.authoring["model"]
    database = usage.sources.authoring["database"]
    assert isinstance(model, IRSource)
    assert isinstance(database, IRSource)
    assert model.path != database.path
    assert {path for path in (model.path, database.path)} <= {
        resource.path for resource in project.workspace.files
    }
