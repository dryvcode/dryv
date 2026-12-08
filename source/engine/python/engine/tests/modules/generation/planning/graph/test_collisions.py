from __future__ import annotations

import pytest

from dryv.engine.contracts.engine import TextFile
from dryv.engine.modules.generation.planning import plan_project
from tests.modules.generation.planning.support import project_from_documents

_EMPTY_IR = """version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
"""

_RENDER_PACK = """version: dryv.pack/v1alpha1
key: collision.pack
source: templates
info:
  title: Collision pack
  version: "1"
plugins:
  - name: jinja
    extensions: [.j2]
"""


@pytest.mark.parametrize(
    ("files", "code"),
    [
        (
            (
                TextFile(path="packs/demo/templates/foo.ts", content="raw"),
                TextFile(path="packs/demo/templates/foo.ts.j2", content="rendered"),
            ),
            "planner.path.collision",
        ),
        (
            (
                TextFile(path="packs/demo/templates/User.ts", content="one"),
                TextFile(path="packs/demo/templates/user.ts", content="two"),
            ),
            "planner.path.portability_collision",
        ),
    ],
)
def test_global_path_collisions_fail_before_rendering(
    files: tuple[TextFile, ...],
    code: str,
) -> None:
    project = project_from_documents(
        ir=_EMPTY_IR,
        manifests={"demo": _RENDER_PACK},
        resources=files,
    )

    plan = plan_project(project)

    assert plan.success is False
    assert [item.code for item in plan.diagnostics if item.severity == "error"] == [code]


def test_cross_pack_collision_is_project_wide() -> None:
    pack_a = _RENDER_PACK.replace("collision.pack", "pack.a")
    pack_b = _RENDER_PACK.replace("collision.pack", "pack.b")
    project = project_from_documents(
        ir=_EMPTY_IR,
        manifests={"a": pack_a, "b": pack_b},
        resources=(
            TextFile(path="packs/a/templates/shared.txt", content="a"),
            TextFile(path="packs/b/templates/shared.txt", content="b"),
        ),
    )

    plan = plan_project(project)

    assert plan.success is False
    assert plan.diagnostics[-1].code == "planner.path.collision"
    assert "pack='a'" in plan.diagnostics[-1].message
    assert "pack='b'" in plan.diagnostics[-1].message
