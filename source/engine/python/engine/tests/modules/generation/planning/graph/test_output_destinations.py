from __future__ import annotations

from dryv.engine.contracts.engine import EngineProject, TextFile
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
      $ref: '#/groups/accounts'
groups:
  accounts:
    description: Accounts
"""

_PACK = """\
version: dryv.pack/v1alpha1
key: slotted.pack
source: templates
info:
  title: Slotted pack
  version: "1"
selections:
  schemas:
    subject: schema
    scope: each
  everything:
    subject: schema
    scope: all
templates:
  model:
    $ref: '#/selections/schemas'
    output:
      name: $(subject.name.kebab)
      path: [$(group.name.kebab)]
  root:
    $ref: '#/selections/everything'
    output:
      destination: app
"""

_RESOURCES = (
    TextFile(path="packs/demo/templates/{model}/$(name).ts", content="model"),
    TextFile(path="packs/demo/templates/{root}/app.module.ts", content="root"),
)


def _project(*, pack_output_slots: dict[str, dict[str, str]] | None = None) -> EngineProject:
    return project_from_documents(
        ir=_IR,
        manifests={"demo": _PACK},
        resources=_RESOURCES,
        destinations={"modules": "src/modules", "app": "src"},
        pack_destinations={"demo": ("modules",)},
        pack_output_slots=pack_output_slots,
    )


def test_output_slot_routes_a_template_to_its_mapped_destination() -> None:
    plan = plan_project(_project(pack_output_slots={"demo": {"app": "app"}}))

    assert plan.success is True, plan.diagnostics
    paths = {
        item.template_key: (item.workspace_path, item.destination_name) for item in plan.artifacts
    }
    assert paths["model"] == ("src/modules/accounts/user.ts", "modules")
    assert paths["root"] == ("src/app.module.ts", "app")


def test_unmapped_output_slot_fails_clearly() -> None:
    plan = plan_project(_project())

    assert plan.success is False
    assert plan.diagnostics[0].code == "usage.pack.destinations.missing"


def test_unknown_output_slot_mapping_fails_clearly() -> None:
    plan = plan_project(_project(pack_output_slots={"demo": {"app": "app", "docs": "app"}}))

    assert plan.success is False
    assert plan.diagnostics[0].code == "usage.pack.destinations.unknown"


def test_output_slot_reference_must_name_a_declared_code_destination() -> None:
    plan = plan_project(_project(pack_output_slots={"demo": {"app": "absent"}}))

    assert plan.success is False
    assert "undeclared code destination 'absent'" in plan.diagnostics[0].message
