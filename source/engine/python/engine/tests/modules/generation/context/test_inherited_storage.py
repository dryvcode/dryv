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
properties:
  primitives:
    Id:
      group: { $ref: '#/groups/default' }
      type: string
      kind: text
schemas:
  BaseEntity:
    group: { $ref: '#/groups/default' }
    abstract: true
    fields:
      id: { kind: property, $ref: '#/properties/primitives/Id' }
    facets:
      storage: { kind: persistent, primary_key: [id] }
  Booking:
    group: { $ref: '#/groups/default' }
    role: entity
    extends: { $ref: '#/schemas/BaseEntity' }
    fields:
      code: { kind: property, $ref: '#/properties/primitives/Id' }
    facets:
      storage:
        name: bookings
        indexes:
          - { name: idx_booking_code, fields: [code], where: { $ref: '#/expressions/ActiveBooking' } }
expressions:
  ActiveBooking:
    group: { $ref: '#/groups/default' }
    value:
      operator: equal
      left: { context: value, path: [code] }
      right: { value: active }
groups:
  default:
    description: Default owning group
"""

_PACK = """\
version: dryv.pack/v1alpha1
key: storage.pack
source: templates
info:
  title: Storage pack
  version: "1"
selections:
  entities:
    subject: schema
    filter:
      all: { role: entity }
    scope: each
templates:
  entity:
    $ref: '#/selections/entities'
"""


def test_storage_facet_exposes_the_inherited_primary_key() -> None:
    project = project_from_documents(
        ir=_IR,
        manifests={"demo": _PACK},
        resources=(
            TextFile(path="packs/demo/templates/{entity}/$(subject.name.kebab).py", content="e"),
        ),
    )
    plan = plan_project(project)
    assert plan.success is True, plan.diagnostics
    entity = next(item for item in plan.artifacts if item.template_key == "entity")

    context = DemandDrivenContextProjector().project(
        project,
        plan,
        entity,
        validate_requirements(
            ContextRequirementSet(
                exact=(
                    ExactContextRequirement(
                        path="schema.facets.storage.indexes[].where.form.comparisons[].left.field.raw"
                    ),
                    ExactContextRequirement(
                        path="schema.facets.storage.indexes[].where.rule.node.kind"
                    ),
                    ExactContextRequirement(path="schema.facets.storage.name"),
                    ExactContextRequirement(path="schema.facets.storage.primary_key[].raw"),
                )
            ),
            InvocationEnvelope(subject="schema", scope="each"),
        ),
    )

    storage = cast(dict[str, Any], context.root)["schema"]["facets"]["storage"]
    assert storage["name"] == "bookings"
    assert storage["primary_key"] == [{"raw": "id"}]
    predicate = storage["indexes"][0]["where"]
    assert predicate["rule"]["node"]["kind"] == "comparison"
    assert predicate["form"]["comparisons"][0]["left"]["field"]["raw"] == "code"


def test_schema_tags_and_null_equality_reach_pack_context() -> None:
    ir = _IR.replace("  Booking:\n", "  Booking:\n    tags: [guard:area]\n").replace(
        "fields: [code], where:", "fields: [code], unique: true, nulls_not_distinct: true, where:"
    )
    project = project_from_documents(
        ir=ir,
        manifests={"demo": _PACK},
        resources=(
            TextFile(
                path="packs/demo/templates/{entity}/$(subject.name.kebab).sql", content="snapshot"
            ),
        ),
    )
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    artifact = next(item for item in plan.artifacts if item.template_key == "entity")
    context = DemandDrivenContextProjector().project(
        project,
        plan,
        artifact,
        validate_requirements(
            ContextRequirementSet(
                exact=(
                    ExactContextRequirement(
                        path="schema.facets.storage.indexes[].nulls_not_distinct"
                    ),
                    ExactContextRequirement(path="schema.tags"),
                )
            ),
            InvocationEnvelope(subject="schema", scope="each"),
        ),
    )
    model = context.root["schema"]
    assert isinstance(model, dict) and model["tags"] == ["guard:area"]
    facets = model["facets"]
    assert isinstance(facets, dict)
    storage = facets["storage"]
    assert isinstance(storage, dict)
    indexes = storage["indexes"]
    assert isinstance(indexes, list)
    index = indexes[0]
    assert isinstance(index, dict) and index["nulls_not_distinct"] is True
