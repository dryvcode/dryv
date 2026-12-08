from __future__ import annotations

from dryv.engine.contracts.engine import TextFile
from dryv.engine.modules.generation.planning import plan_project
from tests.modules.generation.planning.support import project_from_documents

_FEATURE_IR = """version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
groups:
  users: {}
  billing: {}
schemas:
  User:
    group:
      $ref: '#/groups/users'
    feature:
      $ref: '#/features/users'
  Invoice:
    group:
      $ref: '#/groups/billing'
    feature:
      $ref: '#/features/billing'
features:
  users:
    group:
      $ref: '#/groups/users'
  billing:
    group:
      $ref: '#/groups/billing'
"""


def test_barrel_all_preserves_declared_template_order_and_artifact_stream() -> None:
    pack = """version: dryv.pack/v1alpha1
key: exports.pack
source: templates
info:
  title: Exports pack
  version: "1"
selections:
  schemas:
    subject: schema
    scope: each
templates:
  entity:
    $ref: '#/selections/schemas'
  root-index:
    exports:
      - $ref: '#/templates/entity'
"""
    project = project_from_documents(
        ir=_FEATURE_IR,
        manifests={"demo": pack},
        resources=(
            TextFile(
                path="packs/demo/templates/{entity}/$(subject.name.kebab).ts",
                content="entity",
            ),
            TextFile(path="packs/demo/templates/{root-index}/index.ts", content="index"),
        ),
    )

    plan = plan_project(project)

    assert plan.success is True
    root = next(item for item in plan.artifacts if item.template_key == "root-index")
    assert [edge.producer_path for edge in root.exports] == ["invoice.ts", "user.ts"]
    assert [subject.local_name for subject in root.represented_subjects] == [
        "Invoice",
        "User",
    ]


def test_empty_barrel_all_exists_but_empty_barrel_each_does_not() -> None:
    pack_all = """version: dryv.pack/v1alpha1
key: exports.pack
source: templates
info:
  title: Exports pack
  version: "1"
selections:
  events:
    subject: event
    scope: each
templates:
  event:
    $ref: '#/selections/events'
  index:
    exports:
      - $ref: '#/templates/event'
"""
    resources = (
        TextFile(path="packs/demo/templates/{event}/event.ts", content="event"),
        TextFile(path="packs/demo/templates/{index}/index.ts", content="index"),
    )
    all_plan = plan_project(
        project_from_documents(
            ir=_FEATURE_IR,
            manifests={"demo": pack_all},
            resources=resources,
        )
    )
    assert all_plan.success is True
    index_files = [item for item in all_plan.artifacts if item.template_key == "index"]
    assert len(index_files) == 1
    assert index_files[0].exports == ()

    pack_each = pack_all.replace(
        "    exports:\n      - $ref: '#/templates/event'\n",
        "    barrel: each\n    exports:\n      - $ref: '#/templates/event'\n",
    )
    each_plan = plan_project(
        project_from_documents(
            ir=_FEATURE_IR,
            manifests={"demo": pack_each},
            resources=resources,
        )
    )
    assert each_plan.success is True
    assert [item for item in each_plan.artifacts if item.template_key == "index"] == []


def test_barrel_each_preserves_feature_axis_for_multiple_producers() -> None:
    pack = """version: dryv.pack/v1alpha1
key: exports.pack
source: templates
info:
  title: Exports pack
  version: "1"
selections:
  byFeature:
    subject: schema
    scope: collects.feature
templates:
  entity:
    $ref: '#/selections/byFeature'
    output:
      path:
        - $(feature.name.kebab)
  dto:
    $ref: '#/selections/byFeature'
    output:
      path:
        - $(feature.name.kebab)
  feature-index:
    output:
      path:
        - $(feature.name.kebab)
    barrel: each
    exports:
      - $ref: '#/templates/entity'
      - $ref: '#/templates/dto'
"""
    project = project_from_documents(
        ir=_FEATURE_IR,
        manifests={"demo": pack},
        resources=(
            TextFile(path="packs/demo/templates/{entity}/entity.ts", content="entity"),
            TextFile(path="packs/demo/templates/{dto}/dto.ts", content="dto"),
            TextFile(
                path="packs/demo/templates/{feature-index}/index.ts",
                content="index",
            ),
        ),
    )

    plan = plan_project(project)

    assert plan.success is True
    indexes = [item for item in plan.artifacts if item.template_key == "feature-index"]
    assert [item.workspace_path for item in indexes] == [
        "billing/index.ts",
        "users/index.ts",
    ]
    assert [[edge.producer_path for edge in item.exports] for item in indexes] == [
        ["billing/entity.ts", "billing/dto.ts"],
        ["users/entity.ts", "users/dto.ts"],
    ]


def test_barrel_each_rejects_incompatible_declared_axes() -> None:
    pack = """version: dryv.pack/v1alpha1
key: exports.pack
source: templates
info:
  title: Exports pack
  version: "1"
selections:
  eachSchema:
    subject: schema
    scope: each
  byFeature:
    subject: schema
    scope: collects.feature
templates:
  entity:
    $ref: '#/selections/eachSchema'
  feature:
    $ref: '#/selections/byFeature'
    output:
      path:
        - $(feature.name.kebab)
  index:
    barrel: each
    exports:
      - $ref: '#/templates/entity'
      - $ref: '#/templates/feature'
"""
    project = project_from_documents(
        ir=_FEATURE_IR,
        manifests={"demo": pack},
        resources=(
            TextFile(
                path="packs/demo/templates/{entity}/entities/$(subject.name.kebab).ts",
                content="entity",
            ),
            TextFile(path="packs/demo/templates/{feature}/feature.ts", content="feature"),
            TextFile(path="packs/demo/templates/{index}/index.ts", content="index"),
        ),
    )

    plan = plan_project(project)

    assert plan.success is False
    assert plan.diagnostics[-1].code == "planner.export.axis_incompatible"


def test_barrel_to_barrel_works_and_export_cycles_fail() -> None:
    pack = """version: dryv.pack/v1alpha1
key: exports.pack
source: templates
info:
  title: Exports pack
  version: "1"
selections:
  schemas:
    subject: schema
    scope: each
templates:
  entity:
    $ref: '#/selections/schemas'
  models-index:
    exports:
      - $ref: '#/templates/entity'
  root-index:
    exports:
      - $ref: '#/templates/models-index'
"""
    project = project_from_documents(
        ir=_FEATURE_IR,
        manifests={"demo": pack},
        resources=(
            TextFile(
                path="packs/demo/templates/{entity}/entities/$(subject.name.kebab).ts",
                content="entity",
            ),
            TextFile(
                path="packs/demo/templates/{models-index}/models.ts",
                content="models",
            ),
            TextFile(path="packs/demo/templates/{root-index}/index.ts", content="root"),
        ),
    )

    plan = plan_project(project)

    assert plan.success is True
    root = next(item for item in plan.artifacts if item.template_key == "root-index")
    assert [edge.producer_path for edge in root.exports] == ["models.ts"]

    cycle_pack = """version: dryv.pack/v1alpha1
key: exports.pack
source: templates
info:
  title: Exports pack
  version: "1"
templates:
  a:
    exports:
      - $ref: '#/templates/b'
  b:
    exports:
      - $ref: '#/templates/a'
"""
    cycle_plan = plan_project(
        project_from_documents(
            ir=_FEATURE_IR,
            manifests={"demo": cycle_pack},
            resources=(
                TextFile(path="packs/demo/templates/{a}/a.ts", content="a"),
                TextFile(path="packs/demo/templates/{b}/b.ts", content="b"),
            ),
        )
    )
    assert cycle_plan.success is False
    assert cycle_plan.diagnostics[-1].code == "planner.export.cycle"


def test_generation_plan_export_edges_preserve_declared_template_order() -> None:
    pack = """\
version: dryv.pack/v1alpha1
key: order.pack
source: templates
info:
  title: Order pack
  version: "1"
selections:
  schemas:
    subject: schema
    scope: each
templates:
  zeta:
    $ref: '#/selections/schemas'
  alpha:
    $ref: '#/selections/schemas'
  index:
    exports:
      - $ref: '#/templates/zeta'
      - $ref: '#/templates/alpha'
"""
    project = project_from_documents(
        ir=_FEATURE_IR,
        manifests={"demo": pack},
        resources=(
            TextFile(
                path="packs/demo/templates/{zeta}/zeta-$(subject.name.kebab).ts",
                content="zeta",
            ),
            TextFile(
                path="packs/demo/templates/{alpha}/alpha-$(subject.name.kebab).ts",
                content="alpha",
            ),
            TextFile(path="packs/demo/templates/{index}/index.ts", content="index"),
        ),
    )

    plan = plan_project(project)

    assert plan.success is True
    index = next(item for item in plan.artifacts if item.template_key == "index")
    assert [edge.producer_template for edge in index.exports] == [
        "zeta",
        "zeta",
        "alpha",
        "alpha",
    ]
    assert [
        edge.producer_template for edge in plan.export_edges if edge.barrel == index.identity
    ] == ["zeta", "zeta", "alpha", "alpha"]
