from __future__ import annotations

from dryv.engine.contracts.engine import EngineProject, TextFile
from dryv.engine.modules.generation.planning import plan_project
from tests.modules.generation.planning.support import project_from_documents

_PACK = """version: dryv.pack/v1alpha1
key: deterministic.pack
source: templates
info:
  title: Deterministic pack
  version: "1"
selections:
  schemas:
    subject: schema
    scope: each
templates:
  model:
    $ref: '#/selections/schemas'
"""


def _schemas(*names: str) -> str:
    return "\n".join(f"  {name}:\n    group:\n      $ref: '#/groups/core'" for name in names)


def _project(schema_lines: str) -> EngineProject:
    ir = f"""version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
groups:
  core: {{}}
schemas:
{schema_lines}
"""
    return project_from_documents(
        ir=ir,
        manifests={"demo": _PACK},
        resources=(
            TextFile(
                path="packs/demo/templates/{model}/$(subject.name.kebab).rs",
                content="model",
            ),
        ),
    )


def test_repeated_planning_is_equal() -> None:
    project = _project(_schemas("User", "Invoice"))

    first = plan_project(project)
    second = plan_project(project)

    assert first == second
    assert first.public_artifacts() == second.public_artifacts()


def test_registry_insertion_order_does_not_change_plan() -> None:
    first = plan_project(_project(_schemas("User", "Invoice")))
    second = plan_project(_project(_schemas("Invoice", "User")))

    assert first.success is True
    assert second.success is True
    assert first.public_artifacts() == second.public_artifacts()
    assert [item.identity.stable_id for item in first.artifacts] == [
        item.identity.stable_id for item in second.artifacts
    ]
