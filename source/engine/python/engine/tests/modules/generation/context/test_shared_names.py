from __future__ import annotations

from typing import Any, cast

from dryv.engine.contracts.engine import TextFile
from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    ExactContextRequirement,
)
from dryv.engine.modules.generation.context.projection import DemandDrivenContextProjector
from dryv.engine.modules.generation.planning import plan_project
from dryv.engine.modules.generation.templates.paths import (
    InvocationEnvelope,
    validate_requirements,
)
from tests.modules.generation.planning.support import project_from_documents

_IR = """version: dryv.ir/v1alpha1
key: demo
info: { title: Demo, version: "1" }
groups: { users: {}, teams: {} }
operations:
  users.create: { group: { $ref: '#/groups/users' } }
  teams.create: { group: { $ref: '#/groups/teams' } }
  teams.archive: { group: { $ref: '#/groups/teams' } }
"""

_PACK = """version: dryv.pack/v1alpha1
key: demo
source: templates
info: { title: Demo, version: "1" }
selections:
  operations: { subject: operation, scope: each }
templates:
  handler: { $ref: '#/selections/operations' }
"""


def test_only_operations_with_a_common_local_name_are_marked() -> None:
    project = project_from_documents(
        ir=_IR,
        manifests={"demo": _PACK},
        resources=(
            TextFile(
                path="packs/demo/templates/{handler}/$(group.name.kebab)-$(subject.name.kebab).kt",
                content="m",
            ),
        ),
    )
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    requirements = validate_requirements(
        ContextRequirementSet(exact=(ExactContextRequirement(path="file.name_shared"),)),
        InvocationEnvelope(subject="operation", scope="each"),
    )

    shared = {
        artifact.represented_subjects[0].ref: cast(
            dict[str, Any],
            DemandDrivenContextProjector().project(project, plan, artifact, requirements).root,
        )["file"]["name_shared"]
        for artifact in plan.artifacts
    }

    assert shared == {
        "#/operations/users.create": True,
        "#/operations/teams.create": True,
        "#/operations/teams.archive": False,
    }


def test_primary_symbol_collisions_cross_templates_without_imports() -> None:
    project = project_from_documents(
        ir=_IR,
        manifests={
            "demo": _PACK.replace(
                "  handler: { $ref: '#/selections/operations' }",
                """  handler:
    $ref: '#/selections/operations'
    output: { symbol: '$(group.name.pascal)$(subject.name.pascal)' }
  other:
    output: { symbol: TeamsArchive }
""",
            )
        },
        resources=(
            TextFile(
                path="packs/demo/templates/{handler}/$(group.name.kebab)-$(subject.name.kebab).go",
                content="x",
            ),
            TextFile(path="packs/demo/templates/{other}/types.go", content="y"),
        ),
    )
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    requirements = validate_requirements(
        ContextRequirementSet(exact=(ExactContextRequirement(path="file.symbol_shared"),)),
        InvocationEnvelope(subject="operation", scope="each"),
    )
    shared = {
        artifact.represented_subjects[0].ref: cast(
            dict[str, Any],
            DemandDrivenContextProjector().project(project, plan, artifact, requirements).root,
        )["file"]["symbol_shared"]
        for artifact in plan.artifacts
        if artifact.template_key == "handler"
    }
    assert shared == {
        "#/operations/users.create": False,
        "#/operations/teams.create": False,
        "#/operations/teams.archive": True,
    }
