from __future__ import annotations

from typing import Any, cast

import pytest

from dryv.engine.contracts.engine import TextFile
from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    ExactContextRequirement,
)
from dryv.engine.modules.generation.context.projection import DemandDrivenContextProjector
from dryv.engine.modules.generation.planning import plan_project
from dryv.engine.modules.generation.templates.paths import InvocationEnvelope, validate_requirements
from tests.modules.generation.planning.support import project_from_documents

_SET = "{ operator: equal, left: { context: value, path: [code] }, right: { value: a } }"

_IR = """version: dryv.ir/v1alpha1
key: demo
info: { title: Demo, version: "1" }
groups: { default: {} }
properties:
  primitives:
    Code: { group: { $ref: '#/groups/default' }, type: string, kind: text }
expressions:
  Rule:
    group: { $ref: '#/groups/default' }
    value: RULE
schemas:
  Booking:
    group: { $ref: '#/groups/default' }
    fields:
      code: { kind: property, $ref: '#/properties/primitives/Code' }
    invariants:
      - { name: rule, rule: { $ref: '#/expressions/Rule' }, message: Invalid }
"""

_PACK = """version: dryv.pack/v1alpha1
key: demo
source: templates
info: { title: Demo, version: "1" }
selections:
  schemas: { subject: schema, scope: each }
templates:
  model: { $ref: '#/selections/schemas' }
"""


@pytest.mark.parametrize(
    ("kind", "rule"),
    [
        (
            "any-of-all",
            f"{{ operator: or, values: [{{ operator: and, values: [{_SET}, {_SET}] }}, {_SET}] }}",
        ),
        (
            "all-of-any",
            f"{{ operator: and, values: [{{ operator: or, values: [{_SET}, {_SET}] }}, {_SET}] }}",
        ),
    ],
    ids=["any-of-all", "all-of-any"],
)
def test_two_level_invariant_forms_set_their_own_flag(kind: str, rule: str) -> None:
    project = project_from_documents(
        ir=_IR.replace("RULE", rule),
        manifests={"demo": _PACK},
        resources=(
            TextFile(path="packs/demo/templates/{model}/$(subject.name.kebab).py", content="m"),
        ),
    )
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    context = DemandDrivenContextProjector().project(
        project,
        plan,
        plan.artifacts[0],
        validate_requirements(
            ContextRequirementSet(
                exact=tuple(
                    ExactContextRequirement(path=f"schema.invariants[].form.{path}")
                    for path in ("is.all_of_any", "is.any_of_all", "kind")
                )
            ),
            InvocationEnvelope(subject="schema", scope="each"),
        ),
    )

    form = cast(dict[str, Any], context.root)["schema"]["invariants"][0]["form"]
    assert form["kind"] == kind
    assert form["is"] == {
        "any_of_all": kind == "any-of-all",
        "all_of_any": kind == "all-of-any",
    }
