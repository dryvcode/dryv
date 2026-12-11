from __future__ import annotations

from dryv.engine.contracts.engine import TextFile
from dryv.engine.modules.generation.planning import plan_project
from tests.modules.generation.planning.support import project_from_documents

_IR = """version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
schemas:
  User:
    group:
      $ref: '#/groups/default'
groups:
  default:
    description: Default owning group
"""


def test_single_and_named_symbols_bind_to_one_concrete_file() -> None:
    pack = """version: dryv.pack/v1alpha1
key: symbols.pack
source: templates
info:
  title: Symbols pack
  version: "1"
selections:
  schemas:
    subject: schema
    scope: each
templates:
  entity:
    $ref: '#/selections/schemas'
    output:
      symbol: $(subject.name.pascal)Entity
  model:
    $ref: '#/selections/schemas'
    output:
      symbols:
        model: $(subject.name.pascal)
        identifier: $(subject.name.pascal)Id
"""
    project = project_from_documents(
        ir=_IR,
        manifests={"demo": pack},
        resources=(
            TextFile(path="packs/demo/templates/{entity}/entity.py", content="entity"),
            TextFile(path="packs/demo/templates/{model}/model.py", content="model"),
        ),
    )

    plan = plan_project(project)

    assert plan.success is True
    by_template = {item.template_key: item for item in plan.artifacts}
    assert [(item.key, item.value) for item in by_template["entity"].symbols] == [
        (None, "UserEntity")
    ]
    assert [(item.key, item.value) for item in by_template["model"].symbols] == [
        ("identifier", "UserId"),
        ("model", "User"),
    ]


def test_symbol_carrier_is_rejected_for_multi_file_invocation() -> None:
    pack = """version: dryv.pack/v1alpha1
key: symbols.pack
source: templates
info:
  title: Symbols pack
  version: "1"
selections:
  schemas:
    subject: schema
    scope: each
templates:
  controller:
    $ref: '#/selections/schemas'
    output:
      symbol: $(subject.name.pascal)Controller
"""
    project = project_from_documents(
        ir=_IR,
        manifests={"demo": pack},
        resources=(
            TextFile(
                path="packs/demo/templates/{controller}/controller.ts",
                content="controller",
            ),
            TextFile(
                path="packs/demo/templates/{controller}/controller.spec.ts",
                content="spec",
            ),
        ),
    )

    plan = plan_project(project)

    assert plan.success is False
    assert plan.diagnostics[-1].code == "planner.symbol.carrier_ambiguous"
