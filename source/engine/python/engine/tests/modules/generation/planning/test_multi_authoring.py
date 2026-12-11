from __future__ import annotations

from dryv.engine.contracts.engine import EngineProject, TextFile, VirtualFile, VirtualWorkspace
from dryv.engine.modules.generation.planning import plan_project

_PACK = """version: dryv.pack/v1alpha1
key: {key}
source: templates
info:
  title: {title}
  version: "1"
selections:
  schemas:
    subject: schema
    scope: each
templates:
  model:
    $ref: '#/selections/schemas'
"""


def _ir(key: str, *schemas: str) -> str:
    lines = "\n".join(f"  {name}:\n    group:\n      $ref: '#/groups/core'" for name in schemas)
    return f"""version: dryv.ir/v1alpha1
key: {key}
info:
  title: {key}
  version: "1"
groups:
  core: {{}}
schemas:
{lines}
"""


_USAGE = """version: dryv/v1alpha1
sources:
  authoring:
    api: { type: ir, path: api.ir.yaml }
    database: { type: ir, path: database.ir.yaml }
  packs:
    api-pack: { path: packs/api-pack }
    db-pack: { path: packs/db-pack }
destinations:
  ir:
    database-ir:
      path: state/ir
      authoring: { $ref: '#/sources/authoring/database' }
  output:
    path: .
authoring:
  source: { $ref: '#/sources/authoring/api' }
packs:
  api:
    source:
      $ref: '#/sources/packs/api-pack'
      path: .
    destination: { $ref: '#/destinations/output' }
  db:
    source:
      $ref: '#/sources/packs/db-pack'
      path: .
    destination: { $ref: '#/destinations/output' }
    authoring: { $ref: '#/sources/authoring/database' }
"""


def _project() -> EngineProject:
    files: list[VirtualFile] = [
        TextFile(path="dryv.yaml", content=_USAGE),
        TextFile(path="api.ir.yaml", content=_ir("api", "User", "Invoice")),
        TextFile(path="database.ir.yaml", content=_ir("database", "Account", "Ledger")),
        TextFile(
            path="packs/api-pack/dryv.pack.yaml",
            content=_PACK.format(key="demo.api", title="API pack"),
        ),
        TextFile(
            path="packs/api-pack/templates/{model}/api-$(subject.name.kebab).ts",
            content="api model",
        ),
        TextFile(
            path="packs/db-pack/dryv.pack.yaml",
            content=_PACK.format(key="demo.db", title="Database pack"),
        ),
        TextFile(
            path="packs/db-pack/templates/{model}/db-$(subject.name.kebab).rs",
            content="db model",
        ),
    ]
    return EngineProject(workspace=VirtualWorkspace(files=files))


def test_packs_plan_against_their_selected_authoring_source() -> None:
    plan = plan_project(_project())

    assert plan.success, plan.diagnostics
    paths: dict[str, set[str]] = {artifact.pack: set() for artifact in plan.artifacts}
    for artifact in plan.artifacts:
        paths[artifact.pack].add(artifact.workspace_path)

    assert paths["api"] == {"api-user.ts", "api-invoice.ts"}
    assert paths["db"] == {"db-account.rs", "db-ledger.rs"}


def test_two_source_planning_is_deterministic() -> None:
    first = plan_project(_project())
    second = plan_project(_project())

    assert first.success and second.success
    assert first == second
    assert first.public_artifacts() == second.public_artifacts()


def test_pack_selected_source_must_be_materialized() -> None:
    usage = _USAGE.replace(
        "    database: { type: ir, path: database.ir.yaml }",
        "    database: { type: typescript, path: dryv, entrypoint: db.ts }",
    )
    files: list[VirtualFile] = [
        TextFile(path="dryv.yaml", content=usage),
        TextFile(path="api.ir.yaml", content=_ir("api", "User")),
        TextFile(
            path="packs/api-pack/dryv.pack.yaml",
            content=_PACK.format(key="demo.api", title="API pack"),
        ),
        TextFile(
            path="packs/db-pack/dryv.pack.yaml",
            content=_PACK.format(key="demo.db", title="Database pack"),
        ),
    ]
    plan = plan_project(EngineProject(workspace=VirtualWorkspace(files=files)))

    assert not plan.success
    assert any(
        diagnostic.code == "usage.author_not_materialized" and "'database'" in diagnostic.message
        for diagnostic in plan.diagnostics
    )
