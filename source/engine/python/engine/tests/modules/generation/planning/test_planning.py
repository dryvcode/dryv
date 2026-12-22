from __future__ import annotations

from dryv.engine.contracts.engine import TextFile
from dryv.engine.modules.generation.planning import plan_project
from tests.modules.generation.planning.support import project_from_documents


def test_declaration_warnings_are_deduplicated_across_invocations() -> None:
    ir = """version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
schemas:
  Invoice:
    group:
      $ref: '#/groups/default'
  User:
    group:
      $ref: '#/groups/default'
groups:
  default:
    description: Default owning group
"""
    pack = """\
version: dryv.pack/v1alpha1
key: warnings.pack
source: templates
info:
  title: Warnings pack
  version: "1"
selections:
  schemas:
    subject: schema
    scope: each
templates:
  model:
    $ref: '#/selections/schemas'
    output:
      name: model
      path:
        - $(group.name.kebab)
"""
    plan = plan_project(
        project_from_documents(
            ir=ir,
            manifests={"demo": pack},
            resources=(
                TextFile(
                    path="packs/demo/templates/{model}/$(subject.name.kebab).py",
                    content="model",
                ),
            ),
        )
    )

    assert plan.success is True
    assert [item.code for item in plan.diagnostics] == [
        "planner.output.static_name",
    ]
    assert [item.workspace_path for item in plan.artifacts] == [
        "default/invoice.py",
        "default/user.py",
    ]


def test_generation_plan_retains_resolved_pack_inputs_as_typed_planning_state() -> None:
    ir = """\
version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
"""
    pack = """\
version: dryv.pack/v1alpha1
key: inputs.pack
source: templates
info:
  title: Inputs pack
  version: "1"
inputs:
  package_name:
    type: string
    default: example
templates:
  package: {}
"""
    plan = plan_project(
        project_from_documents(
            ir=ir,
            manifests={"demo": pack},
            resources=(
                TextFile(
                    path="packs/demo/templates/{package}/package.txt",
                    content="package",
                ),
            ),
        )
    )

    assert plan.success is True
    assert len(plan.packs) == 1
    planned_pack = plan.packs[0]
    assert planned_pack.activation == "demo"
    assert planned_pack.key == "inputs.pack"
    assert planned_pack.pack_root == "packs/demo"
    assert planned_pack.source_root == "packs/demo/templates"
    assert [(item.name, item.value) for item in planned_pack.inputs] == [
        ("package_name", "example")
    ]


def test_pack_activation_output_override_is_applied_before_file_planning() -> None:
    ir = """\
version: dryv.ir/v1alpha1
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
    pack = """\
version: dryv.pack/v1alpha1
key: override.pack
source: templates
info:
  title: Override pack
  version: "1"
selections:
  schemas:
    subject: schema
    scope: each
templates:
  model:
    $ref: '#/selections/schemas'
    output:
      name: $(subject.name.kebab)
      path:
        - $(group.name.kebab)
        - entities
      symbol: $(subject.name.pascal)Entity
"""
    plan = plan_project(
        project_from_documents(
            ir=ir,
            manifests={"demo": pack},
            pack_outputs={
                "demo": {
                    "model": {
                        "path": ["src", "models"],
                        "symbol": "$(subject.name.pascal)Model",
                    }
                }
            },
            resources=(
                TextFile(
                    path="packs/demo/templates/{model}/$(name).ts",
                    content="model",
                ),
            ),
        )
    )

    assert plan.success is True
    assert [item.workspace_path for item in plan.artifacts] == ["src/models/user.ts"]
    assert [symbol.value for symbol in plan.artifacts[0].symbols] == ["UserModel"]


def test_pack_activation_destination_root_is_prepended_to_default_output() -> None:
    ir = """\
version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
schemas:
  User:
    group:
      $ref: '#/groups/core'
groups:
  core: {}
"""
    pack = """\
version: dryv.pack/v1alpha1
key: rooted.pack
source: templates
info:
  title: Rooted pack
  version: "1"
selections:
  schemas:
    subject: schema
    scope: each
templates:
  model:
    $ref: '#/selections/schemas'
    output:
      name: $(subject.name.kebab)
      path:
        - $(group.name.kebab)
"""
    plan = plan_project(
        project_from_documents(
            ir=ir,
            manifests={"demo": pack},
            destinations={"backend": "apps/backend"},
            pack_destination_roots={"demo": ("src", "models")},
            resources=(TextFile(path="packs/demo/templates/{model}/$(name).ts", content="model"),),
        )
    )

    assert plan.success is True
    assert [item.workspace_path for item in plan.artifacts] == [
        "apps/backend/src/models/core/user.ts"
    ]


def test_pack_activation_destination_root_is_prepended_after_output_override() -> None:
    ir = """\
version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
schemas:
  User:
    group:
      $ref: '#/groups/core'
groups:
  core: {}
"""
    pack = """\
version: dryv.pack/v1alpha1
key: rooted.pack
source: templates
info:
  title: Rooted pack
  version: "1"
selections:
  schemas:
    subject: schema
    scope: each
templates:
  model:
    $ref: '#/selections/schemas'
    output:
      name: $(subject.name.kebab)
      path:
        - $(group.name.kebab)
      symbol: $(subject.name.pascal)Entity
"""
    plan = plan_project(
        project_from_documents(
            ir=ir,
            manifests={"demo": pack},
            destinations={"backend": "apps/backend"},
            pack_destination_roots={"demo": ("src", "models")},
            pack_outputs={"demo": {"model": {"path": ["users"]}}},
            resources=(TextFile(path="packs/demo/templates/{model}/$(name).ts", content="model"),),
        )
    )

    assert plan.success is True
    assert [item.workspace_path for item in plan.artifacts] == [
        "apps/backend/src/models/users/user.ts"
    ]


def test_symbol_only_override_preserves_activation_root_and_template_path() -> None:
    ir = """\
version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
schemas:
  User:
    group:
      $ref: '#/groups/core'
groups:
  core: {}
"""
    pack = """\
version: dryv.pack/v1alpha1
key: rooted.pack
source: templates
info:
  title: Rooted pack
  version: "1"
selections:
  schemas:
    subject: schema
    scope: each
templates:
  model:
    $ref: '#/selections/schemas'
    output:
      name: $(subject.name.kebab)
      path:
        - $(group.name.kebab)
      symbol: $(subject.name.pascal)Entity
"""
    plan = plan_project(
        project_from_documents(
            ir=ir,
            manifests={"demo": pack},
            destinations={"backend": "apps/backend"},
            pack_destination_roots={"demo": ("src", "models")},
            pack_outputs={"demo": {"model": {"symbol": "$(subject.name.pascal)Model"}}},
            resources=(TextFile(path="packs/demo/templates/{model}/$(name).ts", content="model"),),
        )
    )

    assert plan.success is True
    assert [item.workspace_path for item in plan.artifacts] == [
        "apps/backend/src/models/core/user.ts"
    ]
    assert [symbol.value for symbol in plan.artifacts[0].symbols] == ["UserModel"]


def test_pack_activation_output_override_rejects_unknown_template_key() -> None:
    ir = """\
version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
"""
    pack = """\
version: dryv.pack/v1alpha1
key: override.pack
source: templates
info:
  title: Override pack
  version: "1"
templates:
  package: {}
"""
    plan = plan_project(
        project_from_documents(
            ir=ir,
            manifests={"demo": pack},
            pack_outputs={"demo": {"missing": {"path": ["src"]}}},
            resources=(
                TextFile(
                    path="packs/demo/templates/{package}/package.txt",
                    content="package",
                ),
            ),
        )
    )

    assert plan.success is False
    assert [item.code for item in plan.diagnostics] == ["usage.pack.outputs.unknown"]


def test_selected_inputs_gate_files_and_public_exports() -> None:
    pack = """version: dryv.pack/v1alpha1
key: demo
source: templates
info: { title: Demo, version: "1" }
inputs:
  has_models: { type: boolean, selected: models }
selections:
  models: { subject: schema, scope: all }
templates:
  support: { when: has_models }
  model: { $ref: '#/selections/models', when: has_models }
  index: { exports: [{ $ref: '#/templates/model' }], when: has_models }
"""
    base = """version: dryv.ir/v1alpha1
key: demo
info: { title: Demo, version: "1" }
groups: { example: {} }
"""
    for schemas, expected in [
        ("", []),
        (
            "schemas: { 'example.Person': { group: { $ref: '#/groups/example' } } }",
            ["index.txt", "model.txt", "support.txt"],
        ),
    ]:
        plan = plan_project(
            project_from_documents(
                ir=base + schemas,
                manifests={"demo": pack},
                resources=tuple(
                    TextFile(path=f"packs/demo/templates/{{{name}}}/{name}.txt", content=name)
                    for name in ("support", "model", "index")
                ),
            )
        )
        assert plan.success, plan.diagnostics
        assert sorted(item.workspace_path for item in plan.artifacts) == expected
