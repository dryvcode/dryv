from __future__ import annotations

from typing import Any, cast

from dryv.engine.contracts.engine import TextFile
from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    ExactContextRequirement,
)
from dryv.engine.modules.generation.context.projection import DemandDrivenContextProjector
from dryv.engine.modules.generation.planning import plan_project
from dryv.engine.modules.generation.templates.paths import InvocationEnvelope, validate_requirements
from tests.modules.generation.planning.support import project_from_documents

_IR = """version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
operations:
  Base:
    abstract: true
    group: { $ref: '#/groups/default' }
  Middle:
    abstract: true
    group: { $ref: '#/groups/default' }
    extends: { $ref: '#/operations/Base' }
  Leaf:
    group: { $ref: '#/groups/default' }
    extends: { $ref: '#/operations/Middle' }
groups:
  default:
    description: Default owning group
"""

_PACK = """\
version: dryv.pack/v1alpha1
key: lineage.pack
source: templates
info:
  title: Lineage pack
  version: "1"
selections:
  leaves:
    subject: operation
    scope: each
templates:
  leaf:
    $ref: '#/selections/leaves'
"""


def test_operation_context_names_its_base_and_lineage() -> None:
    project = project_from_documents(
        ir=_IR,
        manifests={"demo": _PACK},
        resources=(
            TextFile(path="packs/demo/templates/{leaf}/$(subject.name.kebab).md", content="x"),
        ),
    )
    plan = plan_project(project)
    assert plan.success is True, plan.diagnostics
    artifact = next(item for item in plan.artifacts if item.template_key == "leaf")
    context = DemandDrivenContextProjector().project(
        project,
        plan,
        artifact,
        validate_requirements(
            ContextRequirementSet(
                exact=(
                    ExactContextRequirement(path="operation.extends.name.raw"),
                    ExactContextRequirement(path="operation.lineage[].name.raw"),
                )
            ),
            InvocationEnvelope(subject="operation", scope="each"),
        ),
    )
    operation = cast(dict[str, Any], context.root)["operation"]
    assert operation["extends"]["name"]["raw"] == "Middle"
    assert [item["name"]["raw"] for item in operation["lineage"]] == ["Middle", "Base"]
