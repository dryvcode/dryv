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

_OPERATION_IR = """version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
schemas:
  CreateUserRequest:
    group:
      $ref: '#/groups/default'
    tags: [public]
operations:
  CreateUser:
    group:
      $ref: '#/groups/default'
    role: create
    input:
      schema:
        $ref: '#/schemas/CreateUserRequest'
groups:
  default:
    description: Default owning group
"""


def _dependency_pack(imports: str = "      - $ref: '#/templates/dto'") -> str:
    return f"""version: dryv.pack/v1alpha1
key: deps.pack
source: templates
info:
  title: Dependency pack
  version: "1"
selections:
  schemas:
    subject: schema
    scope: each
  operations:
    subject: operation
    scope: each
templates:
  dto:
    $ref: '#/selections/schemas'
    output:
      symbol: $(subject.name.pascal)Dto
  controller:
    $ref: '#/selections/operations'
    imports:
{imports}
"""


def test_semantic_reference_resolves_only_eligible_generated_representation() -> None:
    project = project_from_documents(
        ir=_OPERATION_IR,
        manifests={"demo": _dependency_pack()},
        resources=(
            TextFile(
                path="packs/demo/templates/{dto}/$(subject.name.kebab).dto.ts",
                content="dto",
            ),
            TextFile(
                path="packs/demo/templates/{controller}/controller.ts",
                content="controller",
            ),
        ),
    )

    plan = plan_project(project)

    assert plan.success is True
    controller = next(item for item in plan.artifacts if item.template_key == "controller")
    assert len(controller.generated_dependencies) == 1
    dependency = controller.generated_dependencies[0]
    assert dependency.producer.template == "dto"
    assert dependency.producer.subject.ref == "#/schemas/CreateUserRequest"
    assert dependency.producer_path == "create-user-request.dto.ts"
    assert [(item.key, item.value) for item in dependency.producer_symbols] == [
        (None, "CreateUserRequestDto")
    ]


def test_missing_representation_contributes_no_dependency() -> None:
    pack = _dependency_pack().replace(
        "  schemas:\n    subject: schema\n    scope: each",
        (
            "  schemas:\n"
            "    subject: schema\n"
            "    filter:\n"
            "      all:\n"
            "        tags: [generated]\n"
            "    scope: each"
        ),
    )
    project = project_from_documents(
        ir=_OPERATION_IR,
        manifests={"demo": pack},
        resources=(
            TextFile(
                path="packs/demo/templates/{dto}/$(subject.name.kebab).dto.ts",
                content="dto",
            ),
            TextFile(
                path="packs/demo/templates/{controller}/controller.ts",
                content="controller",
            ),
        ),
    )

    plan = plan_project(project)

    assert plan.success is True
    controller = next(item for item in plan.artifacts if item.template_key == "controller")
    assert controller.generated_dependencies == ()


def test_multiple_eligible_templates_can_represent_same_semantic_target() -> None:
    pack = _dependency_pack(
        imports=("      - $ref: '#/templates/dto'\n      - $ref: '#/templates/validator'")
    ).replace(
        "  controller:\n",
        (
            "  validator:\n"
            "    $ref: '#/selections/schemas'\n"
            "    output:\n"
            "      symbol: $(subject.name.pascal)Validator\n"
            "  controller:\n"
        ),
    )
    project = project_from_documents(
        ir=_OPERATION_IR,
        manifests={"demo": pack},
        resources=(
            TextFile(
                path="packs/demo/templates/{dto}/$(subject.name.kebab).dto.ts",
                content="dto",
            ),
            TextFile(
                path="packs/demo/templates/{validator}/$(subject.name.kebab).validator.ts",
                content="validator",
            ),
            TextFile(
                path="packs/demo/templates/{controller}/controller.ts",
                content="controller",
            ),
        ),
    )

    plan = plan_project(project)

    assert plan.success is True
    controller = next(item for item in plan.artifacts if item.template_key == "controller")
    assert [item.producer.template for item in controller.generated_dependencies] == [
        "dto",
        "validator",
    ]


def test_generated_dependency_cycles_are_allowed() -> None:
    ir = """version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
schemas:
  A:
    group:
      $ref: '#/groups/default'
    fields:
      b:
        kind: schema
        $ref: '#/schemas/B'
  B:
    group:
      $ref: '#/groups/default'
    fields:
      a:
        kind: schema
        $ref: '#/schemas/A'
groups:
  default:
    description: Default owning group
"""
    pack = """version: dryv.pack/v1alpha1
key: cycle.pack
source: templates
info:
  title: Cycle pack
  version: "1"
selections:
  schemas:
    subject: schema
    scope: each
templates:
  model:
    $ref: '#/selections/schemas'
    imports:
      - $ref: '#/templates/model'
"""
    project = project_from_documents(
        ir=ir,
        manifests={"demo": pack},
        resources=(
            TextFile(
                path="packs/demo/templates/{model}/$(subject.name.kebab).py",
                content="model",
            ),
        ),
    )

    plan = plan_project(project)

    assert plan.success is True
    assert len(plan.generated_dependencies) == 2
    assert {
        (item.consumer.stable_id, item.producer.stable_id) for item in plan.generated_dependencies
    }


def test_multi_file_producer_is_ambiguous_when_consumed_as_one_representation() -> None:
    pack = _dependency_pack().replace(
        "    output:\n      symbol: $(subject.name.pascal)Dto\n",
        "",
    )
    project = project_from_documents(
        ir=_OPERATION_IR,
        manifests={"demo": pack},
        resources=(
            TextFile(
                path="packs/demo/templates/{dto}/dto.ts",
                content="dto",
            ),
            TextFile(
                path="packs/demo/templates/{dto}/dto.spec.ts",
                content="dto spec",
            ),
            TextFile(
                path="packs/demo/templates/{controller}/controller.ts",
                content="controller",
            ),
        ),
    )

    plan = plan_project(project)

    assert plan.success is False
    assert plan.diagnostics[-1].code == "planner.representation.ambiguous"


def test_generated_dependency_lookup_never_crosses_pack_boundary() -> None:
    producer_pack = """\
version: dryv.pack/v1alpha1
key: producer.pack
source: templates
info:
  title: Producer pack
  version: "1"
selections:
  schemas:
    subject: schema
    scope: each
templates:
  dto:
    $ref: '#/selections/schemas'
"""
    consumer_pack = """\
version: dryv.pack/v1alpha1
key: consumer.pack
source: templates
info:
  title: Consumer pack
  version: "1"
selections:
  operations:
    subject: operation
    scope: each
  schemas:
    subject: schema
    scope: each
templates:
  dto:
    $ref: '#/selections/schemas'
  controller:
    $ref: '#/selections/operations'
    imports:
      - $ref: '#/templates/dto'
"""
    project = project_from_documents(
        ir=_OPERATION_IR,
        manifests={"consumer": consumer_pack, "producer": producer_pack},
        resources=(
            TextFile(
                path="packs/producer/templates/{dto}/producer.dto.ts",
                content="producer dto",
            ),
            TextFile(
                path="packs/consumer/templates/{dto}/consumer.dto.ts",
                content="consumer dto",
            ),
            TextFile(
                path="packs/consumer/templates/{controller}/controller.ts",
                content="controller",
            ),
        ),
    )

    plan = plan_project(project)

    assert plan.success is True
    controller = next(
        item
        for item in plan.artifacts
        if item.pack == "consumer" and item.template_key == "controller"
    )
    assert len(controller.generated_dependencies) == 1
    assert controller.generated_dependencies[0].producer_path == "consumer.dto.ts"
    assert controller.generated_dependencies[0].producer.pack == "consumer"


def test_aggregate_consumer_dependencies_preserve_consumer_representation_identity() -> None:
    ir = """version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
schemas:
  A:
    group:
      $ref: '#/groups/default'
    fields:
      target:
        kind: schema
        $ref: '#/schemas/B'
  B:
    group:
      $ref: '#/groups/default'
  C:
    group:
      $ref: '#/groups/default'
    fields:
      target:
        kind: schema
        $ref: '#/schemas/B'
groups:
  default:
    description: Default owning group
"""
    pack = """\
version: dryv.pack/v1alpha1
key: aggregate.pack
source: templates
info:
  title: Aggregate pack
  version: "1"
selections:
  eachSchema:
    subject: schema
    scope: each
  allSchemas:
    subject: schema
    scope: all
templates:
  model:
    $ref: '#/selections/eachSchema'
  registry:
    $ref: '#/selections/allSchemas'
    imports:
      - $ref: '#/templates/model'
"""
    project = project_from_documents(
        ir=ir,
        manifests={"demo": pack},
        resources=(
            TextFile(
                path="packs/demo/templates/{model}/$(subject.name.kebab).py",
                content="model",
            ),
            TextFile(
                path="packs/demo/templates/{registry}/registry.py",
                content="registry",
            ),
        ),
    )

    plan = plan_project(project)

    assert plan.success is True
    registry = next(item for item in plan.artifacts if item.template_key == "registry")
    assert [
        (edge.consumer.subject.local_name, edge.producer.subject.local_name)
        for edge in registry.generated_dependencies
    ] == [("A", "B"), ("C", "B")]


def test_file_context_lists_each_producer_once() -> None:
    ir = """version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
schemas:
  A:
    group:
      $ref: '#/groups/default'
    fields:
      target:
        kind: schema
        $ref: '#/schemas/B'
  B:
    group:
      $ref: '#/groups/default'
  C:
    group:
      $ref: '#/groups/default'
    fields:
      target:
        kind: schema
        $ref: '#/schemas/B'
groups:
  default:
    description: Default owning group
"""
    pack = """\
version: dryv.pack/v1alpha1
key: aggregate.pack
source: templates
info:
  title: Aggregate pack
  version: "1"
selections:
  eachSchema:
    subject: schema
    scope: each
  allSchemas:
    subject: schema
    scope: all
templates:
  model:
    $ref: '#/selections/eachSchema'
  registry:
    $ref: '#/selections/allSchemas'
    imports:
      - $ref: '#/templates/model'
"""
    project = project_from_documents(
        ir=ir,
        manifests={"demo": pack},
        resources=(
            TextFile(
                path="packs/demo/templates/{model}/$(subject.name.kebab).py",
                content="model",
            ),
            TextFile(
                path="packs/demo/templates/{registry}/registry.py",
                content="registry",
            ),
        ),
    )

    plan = plan_project(project)
    assert plan.success is True
    registry = next(item for item in plan.artifacts if item.template_key == "registry")

    context = DemandDrivenContextProjector().project(
        project,
        plan,
        registry,
        validate_requirements(
            ContextRequirementSet(
                exact=(ExactContextRequirement(path="file.dependencies[].target.name.raw"),)
            ),
            InvocationEnvelope(subject="schema", scope="all"),
        ),
    )

    # A and C both reach B; the registry file still depends on B once.
    root = cast(dict[str, Any], context.root)
    assert root["file"]["dependencies"] == [{"target": {"name": {"raw": "B"}}}]


def test_members_import_links_the_aggregate_to_its_own_members() -> None:
    ir = """version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
schemas:
  A:
    group:
      $ref: '#/groups/default'
    fields:
      target:
        kind: schema
        $ref: '#/schemas/B'
  B:
    group:
      $ref: '#/groups/default'
groups:
  default:
    description: Default owning group
"""
    pack = """\
version: dryv.pack/v1alpha1
key: aggregate.pack
source: templates
info:
  title: Aggregate pack
  version: "1"
selections:
  eachSchema:
    subject: schema
    scope: each
  allSchemas:
    subject: schema
    scope: all
templates:
  model:
    $ref: '#/selections/eachSchema'
  registry:
    $ref: '#/selections/allSchemas'
    imports:
      - $ref: '#/templates/model'
        members: true
"""
    project = project_from_documents(
        ir=ir,
        manifests={"demo": pack},
        resources=(
            TextFile(
                path="packs/demo/templates/{model}/$(subject.name.kebab).py",
                content="model",
            ),
            TextFile(
                path="packs/demo/templates/{registry}/registry.py",
                content="registry",
            ),
        ),
    )

    plan = plan_project(project)

    assert plan.success is True
    registry = next(item for item in plan.artifacts if item.template_key == "registry")
    # Each member links to its own model file; A's reference to B is linked as before.
    assert sorted(
        (edge.consumer.subject.local_name, edge.producer.subject.local_name)
        for edge in registry.generated_dependencies
    ) == [("A", "A"), ("A", "B"), ("B", "B")]


def test_transitive_import_reaches_entities_behind_projections() -> None:
    ir = """version: dryv.ir/v1alpha1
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
  Booking:
    group: { $ref: '#/groups/default' }
    role: entity
    fields:
      id: { kind: property, $ref: '#/properties/primitives/Id' }
  BookingPublic:
    group: { $ref: '#/groups/default' }
    projection:
      source: { $ref: '#/schemas/Booking' }
      purpose: read
      fields:
        id: { from: id }
  BookingResponse:
    group: { $ref: '#/groups/default' }
    fields:
      booking: { kind: schema, $ref: '#/schemas/BookingPublic' }
groups:
  default:
    description: Default owning group
"""
    pack = """\
version: dryv.pack/v1alpha1
key: transitive.pack
source: templates
info:
  title: Transitive pack
  version: "1"
selections:
  entities:
    subject: schema
    filter:
      all: { role: entity }
    scope: each
  responses:
    subject: schema
    scope: each
templates:
  entity:
    $ref: '#/selections/entities'
  response:
    $ref: '#/selections/responses'
    imports:
      - $ref: '#/templates/entity'
        transitive: true
"""
    project = project_from_documents(
        ir=ir,
        manifests={"demo": pack},
        resources=(
            TextFile(path="packs/demo/templates/{entity}/$(subject.name.kebab).py", content="e"),
            TextFile(path="packs/demo/templates/{response}/$(subject.name.kebab).txt", content="r"),
        ),
    )

    plan = plan_project(project)

    assert plan.success is True, plan.diagnostics
    response = next(
        item
        for item in plan.artifacts
        if item.template_key == "response" and item.workspace_path.endswith("booking-response.txt")
    )
    # BookingResponse -> BookingPublic -> (projection source) Booking.
    assert [edge.producer.subject.local_name for edge in response.generated_dependencies] == [
        "Booking"
    ]


def test_external_entity_types_do_not_require_non_entity_schema_coverage() -> None:
    ir = """version: dryv.ir/v1alpha1
key: entity-owner
info: {title: Entity owner, version: '1'}
groups: {default: {}}
properties:
  primitives:
    Id: {group: {$ref: '#/groups/default'}, type: string, kind: text}
schemas:
  Item:
    group: {$ref: '#/groups/default'}
    role: entity
    fields: {id: {kind: property, $ref: '#/properties/primitives/Id'}}
  Request: {group: {$ref: '#/groups/default'}}
  Response:
    group: {$ref: '#/groups/default'}
    fields: {item: {kind: schema, $ref: '#/schemas/Item'}}
"""
    consumer = """version: dryv.pack/v1alpha1
key: fixture.types
source: templates
info: {title: Types, version: '1'}
needs: {schema.entity.types: {required: false}}
selections:
  schemas: {subject: schema, scope: each, filter: {not: {role: entity}}}
templates:
  model:
    $ref: '#/selections/schemas'
    output: {name: $(subject.name.kebab), symbol: $(subject.name.pascal)}
    imports:
      - {$ref: '#/needs/schema.entity.types'}
provides: {schema.types: {$ref: '#/templates/model'}}
"""
    provider = """version: dryv.pack/v1alpha1
key: fixture.entities
source: templates
info: {title: Entities, version: '1'}
selections:
  schemas: {subject: schema, scope: each, filter: {all: {role: entity}}}
templates:
  entity:
    $ref: '#/selections/schemas'
    output: {name: $(subject.name.kebab), symbol: $(subject.name.pascal)}
provides: {schema.entity.types: {$ref: '#/templates/entity'}}
"""
    project = project_from_documents(
        ir=ir,
        manifests={"types": consumer, "entities": provider},
        bindings={"types": {"schema.entity.types": "entities"}},
        resources=(
            TextFile(path="packs/types/templates/{model}/$(name).ts", content="model"),
            TextFile(path="packs/entities/templates/{entity}/$(name).ts", content="entity"),
        ),
        destinations={"types": "types", "entities": "entities"},
        pack_destinations={"types": ["types"], "entities": ["entities"]},
    )
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    models = [item for item in plan.artifacts if item.template_key == "model"]
    assert len(models) == 2
    assert sorted(len(item.generated_dependencies) for item in models) == [0, 1]
