from __future__ import annotations

from dryv.engine.contracts.engine import TextFile
from dryv.engine.modules.generation.planning import plan_project
from tests.modules.generation.planning.support import project_from_documents

_IR = """version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
groups:
  users: {}
schemas:
  User:
    group:
      $ref: '#/groups/users'
    feature:
      $ref: '#/features/users'
features:
  users:
    group:
      $ref: '#/groups/users'
"""

_PACK = """version: dryv.pack/v1alpha1
key: demo.pack
source: templates
info:
  title: Demo pack
  version: "1"
plugins:
  - name: jinja
    extensions: [.j2]
selections:
  schemas:
    subject: schema
    scope: each
templates:
  entity:
    $ref: '#/selections/schemas'
    output:
      name: $(subject.name.kebab)
      path:
        - $(feature.name.kebab)
"""


def test_global_and_selection_resources_expand_before_rendering() -> None:
    project = project_from_documents(
        ir=_IR,
        manifests={"demo": _PACK},
        destinations={"generated": "generated"},
        pack_destinations={"demo": ("generated",)},
        resources=(
            TextFile(path="packs/demo/templates/README.md", content="raw"),
            TextFile(path="packs/demo/templates/global.py.j2", content="rendered"),
            TextFile(
                path="packs/demo/templates/src/{entity}/entities/$(name).py.j2",
                content="entity",
            ),
            TextFile(
                path="packs/demo/templates/src/{entity}/tests/$(subject.name.kebab)_test.py",
                content="raw test",
            ),
        ),
    )

    plan = plan_project(project)

    assert plan.success is True
    assert [item.workspace_path for item in plan.artifacts] == [
        "generated/README.md",
        "generated/global.py",
        "generated/src/users/entities/user.py",
        "generated/src/users/tests/user_test.py",
    ]
    assert [(item.workspace_path, item.mode, item.renderer) for item in plan.artifacts] == [
        ("generated/README.md", "raw", None),
        ("generated/global.py", "rendered", "jinja"),
        ("generated/src/users/entities/user.py", "rendered", "jinja"),
        ("generated/src/users/tests/user_test.py", "raw", None),
    ]
    entity_files = [item for item in plan.artifacts if item.template_key == "entity"]
    assert len(entity_files) == 2
    assert {item.source_resource.source_relative_path for item in entity_files} == {
        "src/{entity}/entities/$(name).py.j2",
        "src/{entity}/tests/$(subject.name.kebab)_test.py",
    }
    assert all(item.represented_subjects[0].stable_id == "#/schemas/User" for item in entity_files)


def test_scope_all_zero_matches_still_expands_one_template_invocation() -> None:
    pack = """version: dryv.pack/v1alpha1
key: demo.pack
source: templates
info:
  title: Demo pack
  version: "1"
selections:
  none:
    subject: event
    scope: all
templates:
  registry:
    $ref: '#/selections/none'
"""
    project = project_from_documents(
        ir=_IR,
        manifests={"demo": pack},
        resources=(
            TextFile(
                path="packs/demo/templates/{registry}/registry.txt",
                content="registry",
            ),
        ),
    )

    plan = plan_project(project)

    assert plan.success is True
    assert len(plan.invocations) == 1
    assert len(plan.artifacts) == 1
    assert plan.artifacts[0].represented_subjects == ()
    assert plan.artifacts[0].workspace_path == "registry.txt"


def test_multiple_usage_destination_aliases_are_not_guessed() -> None:
    project = project_from_documents(
        ir=_IR,
        manifests={"demo": _PACK},
        destinations={"one": "one", "two": "two"},
        pack_destinations={"demo": ("one", "two")},
        resources=(
            TextFile(
                path="packs/demo/templates/src/{entity}/$(subject.name.kebab).py",
                content="entity",
            ),
        ),
    )

    plan = plan_project(project)

    assert plan.success is True
    assert all(item.workspace_path.startswith("one/") for item in plan.artifacts)


def test_collects_group_expands_one_file_per_canonical_group() -> None:
    pack = """\
version: dryv.pack/v1alpha1
key: group.pack
source: templates
info:
  title: Group pack
  version: "1"
selections:
  byGroup:
    subject: schema
    scope: collects.group
templates:
  group:
    $ref: '#/selections/byGroup'
    output:
      path:
        - $(group.name.kebab)
"""
    project = project_from_documents(
        ir=_IR,
        manifests={"demo": pack},
        resources=(TextFile(path="packs/demo/templates/{group}/group.txt", content="group"),),
    )

    plan = plan_project(project)

    assert plan.success is True
    assert [item.workspace_path for item in plan.artifacts] == ["users/group.txt"]
    assert plan.artifacts[0].partition is not None
    assert plan.artifacts[0].partition.axis.kind == "group"


def test_template_entry_without_discovered_resources_is_a_planning_error() -> None:
    pack = """\
version: dryv.pack/v1alpha1
key: missing.pack
source: templates
info:
  title: Missing pack
  version: "1"
selections:
  events:
    subject: event
    scope: each
templates:
  event:
    $ref: '#/selections/events'
"""
    project = project_from_documents(
        ir=_IR,
        manifests={"demo": pack},
        resources=(TextFile(path="packs/demo/templates/README.md", content="global"),),
    )

    plan = plan_project(project)

    assert plan.success is False
    assert plan.diagnostics[-1].code == "pack.source.template_marker_missing"
    assert "event" in plan.diagnostics[-1].message


def test_collected_definitions_keep_distinct_symbols_in_one_domain_file() -> None:
    ir = _IR.replace("schemas:\n", "schemas:\n  Admin: {group: {$ref: '#/groups/users'}}\n")
    pack = (
        _PACK.replace("scope: each", "scope: collects.group")
        .replace(
            "name: $(subject.name.kebab)", "symbol: $(group.name.pascal)$(subject.name.pascal)"
        )
        .replace("$(feature.name.kebab)", "$(group.name.kebab)")
    )
    project = project_from_documents(
        ir=ir,
        manifests={"demo": pack},
        resources=(TextFile(path="packs/demo/templates/{entity}/models.rs.j2", content="types"),),
    )
    plan = plan_project(project)
    assert plan.success
    assert [item.workspace_path for item in plan.artifacts] == ["users/models.rs"]
    assert {
        subject.local_name: symbol.value for subject, symbol in plan.invocations[0].output.members
    } == {
        "Admin": "UsersAdmin",
        "User": "UsersUser",
    }
