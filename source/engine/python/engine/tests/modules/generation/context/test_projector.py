from __future__ import annotations

from typing import Any, cast

import pytest

from dryv.engine.contracts.engine import EngineProject, TextFile, VirtualFile, VirtualWorkspace
from dryv.engine.contracts.generation.packs import PackInputDeclaration
from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    ExactContextRequirement,
)
from dryv.engine.contracts.semantic import DryvIR, Info, SchemaField
from dryv.engine.modules.generation.context.projection import (
    ContextProjectionError,
    DemandDrivenContextProjector,
)
from dryv.engine.modules.generation.persistence.schemas import field_plan
from dryv.engine.modules.generation.planning import plan_project
from dryv.engine.modules.generation.templates.paths import (
    DeclaredInput,
    InvocationEnvelope,
    ValidatedRequirements,
    validate_requirements,
)


def _project() -> EngineProject:
    return EngineProject(
        workspace=VirtualWorkspace(
            files=[
                TextFile(
                    path="dryv.yaml",
                    content=(
                        "version: dryv/v1alpha1\n"
                        "sources:\n"
                        "  authoring:\n"
                        "    ir: { type: ir, path: dryv.ir.yaml }\n"
                        "  packs:\n"
                        "    local: { path: packs }\n"
                        "destinations:\n"
                        "  demo: { path: . }\n"
                        "authoring:\n"
                        "  source: { $ref: '#/sources/authoring/ir' }\n"
                        "packs:\n"
                        "  demo:\n"
                        "    source: { $ref: '#/sources/packs/local', path: demo }\n"
                        "    destination: { $ref: '#/destinations/demo' }\n"
                        "    inputs:\n"
                        "      package_name: '@demo/types'\n"
                    ),
                ),
                TextFile(
                    path="dryv.ir.yaml",
                    content=(
                        """version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: '1'
properties:
  primitives:
    Money:
      group:
        $ref: '#/groups/default'
      type: number
      kind: decimal
      precision: 12
      scale: 2
schemas:
  Invoice:
    group:
      $ref: '#/groups/default'
    fields:
      amount:
        kind: property
        $ref: '#/properties/primitives/Money'
groups:
  default:
    description: Default owning group
themes:
  Brand:
    group:
      $ref: '#/groups/default'
    tokens:
      ink: { kind: color, value: '#10201a' }
      inkAlias: { kind: color, value: { token: ink } }
    roles:
      content.primary: { token: inkAlias }
    modes: {}
views:
  Home:
    group: { $ref: '#/groups/default' }
applications:
  demo:
    groups: [{ $ref: '#/groups/default' }]
    theme: { $ref: '#/themes/Brand' }
    destinations:
      home: { view: { $ref: '#/views/Home' } }
    transitions: {}
"""
                    ),
                ),
                TextFile(
                    path="packs/demo/dryv.pack.yaml",
                    content=(
                        "version: dryv.pack/v1alpha1\n"
                        "key: demo\n"
                        "source: templates\n"
                        "info:\n"
                        "  title: Demo\n"
                        "  version: '1'\n"
                        "plugins:\n"
                        "  - name: jinja\n"
                        "    extensions: [.j2]\n"
                        "inputs:\n"
                        "  package_name:\n"
                        "    type: string\n"
                        "selections:\n"
                        "  schemas:\n"
                        "    subject: schema\n"
                        "    scope: each\n"
                        "templates:\n"
                        "  schema:\n"
                        "    $ref: '#/selections/schemas'\n"
                        "    output:\n"
                        "      symbol: $(subject.name.pascal)Entity\n"
                    ),
                ),
                TextFile(
                    path="packs/demo/templates/{schema}/$(subject.name.kebab).ts.j2",
                    content="{{ file.symbol }}",
                ),
            ]
        )
    )


def _operation_input_project() -> EngineProject:
    base = _project()
    files: list[VirtualFile] = []
    for file in base.workspace.files:
        if file.path == "dryv.yaml":
            files.append(
                TextFile(
                    path=file.path,
                    content=(
                        "version: dryv/v1alpha1\n"
                        "sources:\n"
                        "  authoring:\n"
                        "    ir: { type: ir, path: dryv.ir.yaml }\n"
                        "  packs:\n"
                        "    local: { path: packs }\n"
                        "destinations:\n"
                        "  demo: { path: . }\n"
                        "authoring:\n"
                        "  source: { $ref: '#/sources/authoring/ir' }\n"
                        "packs:\n"
                        "  demo:\n"
                        "    source: { $ref: '#/sources/packs/local', path: demo }\n"
                        "    destination: { $ref: '#/destinations/demo' }\n"
                    ),
                )
            )
        elif file.path == "dryv.ir.yaml":
            assert isinstance(file, TextFile)
            content = file.content.replace(
                "        $ref: '#/properties/primitives/Money'\ngroups:",
                "        $ref: '#/properties/primitives/Money'\n"
                "        optional: true\n"
                "        nullable: true\n"
                "        array: { min: 1, max: 4 }\n"
                "groups:",
            ).replace(
                "themes:\n",
                "operations:\n"
                "  CreateInvoice:\n"
                "    group: { $ref: '#/groups/default' }\n"
                "    input:\n"
                "      schema: { $ref: '#/schemas/Invoice' }\n"
                "themes:\n",
            )
            files.append(TextFile(path=file.path, content=content))
        elif file.path == "packs/demo/dryv.pack.yaml":
            files.append(
                TextFile(
                    path=file.path,
                    content=(
                        "version: dryv.pack/v1alpha1\n"
                        "key: demo\n"
                        "source: templates\n"
                        "info: { title: Demo, version: '1' }\n"
                        "plugins:\n"
                        "  - name: jinja\n"
                        "    extensions: [.j2]\n"
                        "selections:\n"
                        "  operations:\n"
                        "    subject: operation\n"
                        "    scope: all\n"
                        "templates:\n"
                        "  operations:\n"
                        "    $ref: '#/selections/operations'\n"
                        "    output: { name: input-fields }\n"
                    ),
                )
            )
        elif file.path != "packs/demo/templates/{schema}/$(subject.name.kebab).ts.j2":
            files.append(file)
    files.append(
        TextFile(
            path="packs/demo/templates/operations/{operations}/$(name).md.j2",
            content=(
                "{% for operation in operations %}"
                "{% for field in operation.input.fields %}"
                "{{ field.array.has_min }}|{{ field.array.min }}|"
                "{{ field.nullable }}|{{ field.optional }}"
                "{% endfor %}{% endfor %}"
            ),
        )
    )
    return EngineProject(workspace=VirtualWorkspace(files=files))


def test_projector_materializes_only_requested_primitive_path() -> None:
    project = _project()
    plan = plan_project(project)
    assert plan.success
    artifact = plan.artifacts[0]
    requirements = validate_requirements(
        ContextRequirementSet(
            exact=(
                ExactContextRequirement(path="file.symbol"),
                ExactContextRequirement(path="pack.inputs.package_name"),
                ExactContextRequirement(
                    path="schema.fields[].value.property.primitive.constraints.precision"
                ),
                ExactContextRequirement(
                    path="schema.fields[].value.property.primitive.constraints.scale"
                ),
                ExactContextRequirement(path="schema.name.pascal"),
            )
        ),
        InvocationEnvelope(
            subject="schema",
            scope="each",
            inputs=(
                DeclaredInput(
                    "package_name",
                    PackInputDeclaration(type="string"),
                ),
            ),
        ),
    )

    context = DemandDrivenContextProjector().project(
        project,
        plan,
        artifact,
        requirements,
    )

    assert context.root == {
        "file": {"symbol": "InvoiceEntity"},
        "pack": {"inputs": {"package_name": "@demo/types"}},
        "schema": {
            "fields": [
                {
                    "value": {
                        "property": {
                            "primitive": {
                                "constraints": {
                                    "precision": 12,
                                    "scale": 2,
                                }
                            }
                        }
                    }
                }
            ],
            "name": {"pascal": "Invoice"},
        },
    }


def test_operation_schema_input_projects_array_nullability_and_presence() -> None:
    project = _operation_input_project()
    plan = plan_project(project)
    assert plan.success
    artifact = plan.artifacts[0]
    requirements = validate_requirements(
        ContextRequirementSet(
            exact=(
                ExactContextRequirement(path="operations[].input.fields[].array.has_min"),
                ExactContextRequirement(path="operations[].input.fields[].array.min"),
                ExactContextRequirement(path="operations[].input.fields[].nullable"),
                ExactContextRequirement(path="operations[].input.fields[].optional"),
            )
        ),
        InvocationEnvelope(subject="operation", scope="all", inputs=()),
    )

    context = DemandDrivenContextProjector().project(
        project,
        plan,
        artifact,
        requirements,
    )

    operations = context.root["operations"]
    assert isinstance(operations, list)
    first_operation = operations[0]
    assert isinstance(first_operation, dict)
    operation_input = first_operation["input"]
    assert isinstance(operation_input, dict)
    input_fields = operation_input["fields"]
    assert isinstance(input_fields, list)
    field = input_fields[0]
    assert field == {
        "array": {"has_min": True, "min": 1},
        "nullable": True,
        "optional": True,
    }


def test_projector_resolves_application_theme_aliases() -> None:
    project = _project()
    plan = plan_project(project)
    assert plan.success
    artifact = plan.artifacts[0]
    requirements = validate_requirements(
        ContextRequirementSet(
            exact=(
                ExactContextRequirement(path="application.destinations[].name.kebab"),
                ExactContextRequirement(path="application.destinations[].view.id"),
                ExactContextRequirement(path="application.theme.name.raw"),
                ExactContextRequirement(path="application.theme.roles[].role"),
                ExactContextRequirement(path="application.theme.roles[].token.kind"),
                ExactContextRequirement(path="application.theme.roles[].token.name"),
                ExactContextRequirement(path="application.theme.roles[].token.value_json"),
            )
        ),
        InvocationEnvelope(subject="schema", scope="each", inputs=()),
    )

    context = DemandDrivenContextProjector().project(
        project,
        plan,
        artifact,
        requirements,
    )

    assert context.root["application"] == {
        "destinations": [{"name": {"kebab": "home"}, "view": {"id": "#/views/Home"}}],
        "theme": {
            "name": {"raw": "Brand"},
            "roles": [
                {
                    "role": "content.primary",
                    "token": {
                        "name": "inkAlias",
                        "kind": "color",
                        "value_json": '"#10201a"',
                    },
                }
            ],
        },
    }


def _schema_requirements(*paths: str) -> ValidatedRequirements:
    return validate_requirements(
        ContextRequirementSet(
            exact=tuple(ExactContextRequirement(path=path) for path in sorted(paths))
        ),
        InvocationEnvelope(subject="schema", scope="each"),
    )


def test_projector_omits_every_unrequested_schema_field() -> None:
    project = _project()
    plan = plan_project(project)
    assert plan.success
    artifact = plan.artifacts[0]

    context = DemandDrivenContextProjector().project(
        project,
        plan,
        artifact,
        _schema_requirements("schema.name.pascal"),
    )

    assert context.root == {
        "schema": {
            "name": {
                "pascal": "Invoice",
            }
        }
    }


def test_projector_materializes_only_requested_classification_flags() -> None:
    project = _project()
    plan = plan_project(project)
    assert plan.success

    context = DemandDrivenContextProjector().project(
        project,
        plan,
        plan.artifacts[0],
        _schema_requirements(
            "schema.fields[].value.is.boolean",
            "schema.fields[].value.is.number",
        ),
    )

    assert context.root == {
        "schema": {
            "fields": [
                {
                    "value": {
                        "is": {
                            "boolean": False,
                            "number": True,
                        }
                    }
                }
            ]
        }
    }


def test_projector_presence_facts_do_not_use_truthiness() -> None:
    project = _project()
    ir_file = next(file for file in project.workspace.files if file.path == "dryv.ir.yaml")
    assert isinstance(ir_file, TextFile)
    project = EngineProject(
        workspace=VirtualWorkspace(
            files=[
                ir_file.model_copy(
                    update={
                        "content": ir_file.content.replace(
                            "      precision: 12\n",
                            "      precision: 12\n      range: { min: 0 }\n",
                        )
                    }
                )
                if file is ir_file
                else file
                for file in project.workspace.files
            ]
        )
    )
    plan = plan_project(project)
    assert plan.success

    context = DemandDrivenContextProjector().project(
        project,
        plan,
        plan.artifacts[0],
        _schema_requirements("schema.fields[].value.property.primitive.constraints.range.has_min"),
    )

    assert context.root == {
        "schema": {
            "fields": [
                {
                    "value": {
                        "property": {"primitive": {"constraints": {"range": {"has_min": True}}}}
                    }
                }
            ]
        }
    }


def test_projector_reports_typed_projection_evidence() -> None:
    project = _project()
    plan = plan_project(project)
    assert plan.success
    artifact = plan.artifacts[0]

    result = DemandDrivenContextProjector().project_with_evidence(
        project,
        plan,
        artifact,
        _schema_requirements("file.symbol", "schema.name.pascal"),
    )

    assert result.context.root == {
        "file": {"symbol": "InvoiceEntity"},
        "schema": {"name": {"pascal": "Invoice"}},
    }
    assert result.requested_paths == ("file.symbol", "schema.name.pascal")
    assert result.materialized_paths == ("file.symbol", "schema.name.pascal")
    assert [(item.path, item.provider, item.provenance) for item in result.evidence] == [
        ("file.symbol", "planning", "planning"),
        ("schema.name.pascal", "semantic", "semantic-derived"),
    ]
    assert [(item.path, item.semantic_refs) for item in result.evidence] == [
        ("file.symbol", ()),
        ("schema.name.pascal", ("#/schemas/Invoice",)),
    ]
    assert result.cache_hits >= 0
    assert result.cache_misses >= 0


def test_projection_work_is_bounded_by_demand_not_unrelated_schema_count() -> None:
    small = _project()
    ir_file = next(file for file in small.workspace.files if file.path == "dryv.ir.yaml")
    assert isinstance(ir_file, TextFile)
    unrelated = "".join(f"  Unused{index}: {{}}\n" for index in range(100))
    large_ir = ir_file.model_copy(update={"content": ir_file.content + unrelated})
    large = EngineProject(
        workspace=VirtualWorkspace(
            files=[
                large_ir if file.path == "dryv.ir.yaml" else file for file in small.workspace.files
            ]
        )
    )

    results = []
    for project in (small, large):
        plan = plan_project(project)
        assert plan.success
        artifact = next(item for item in plan.artifacts if item.workspace_path == "invoice.ts")
        results.append(
            DemandDrivenContextProjector().project_with_evidence(
                project,
                plan,
                artifact,
                _schema_requirements("schema.name.pascal"),
            )
        )

    assert results[0].requested_paths == results[1].requested_paths
    assert results[0].materialized_paths == results[1].materialized_paths
    assert results[0].cache_misses == results[1].cache_misses


def test_projector_materializes_inactive_property_variant_as_null() -> None:
    project = _project()
    plan = plan_project(project)
    assert plan.success
    artifact = plan.artifacts[0]

    context = DemandDrivenContextProjector().project(
        project,
        plan,
        artifact,
        _schema_requirements(
            "schema.fields[].value.kind",
            "schema.fields[].value.property.enum",
            "schema.fields[].value.property.kind",
        ),
    )

    assert context.root == {
        "schema": {
            "fields": [
                {
                    "value": {
                        "kind": "property",
                        "property": {
                            "enum": None,
                            "kind": "primitive",
                        },
                    }
                }
            ]
        }
    }


def test_projector_omits_inactive_recursive_type_variant_fields() -> None:
    project = _project()
    ir_file = next(file for file in project.workspace.files if file.path == "dryv.ir.yaml")
    assert isinstance(ir_file, TextFile)
    generic_ir = ir_file.content.replace(
        "schemas:\n",
        (
            "  generics:\n"
            "    Page:\n"
            "      group:\n"
            "        $ref: '#/groups/default'\n"
            "      kind: definition\n"
            "      parameters:\n"
            "        - name: T\n"
            "      value:\n"
            "        kind: object\n"
            "        fields:\n"
            "          items:\n"
            "            kind: array\n"
            "            items:\n"
            "              kind: parameter\n"
            "              name: T\n"
            "          total:\n"
            "            kind: reference\n"
            "            $ref: '#/properties/primitives/Money'\n"
            "        required: [items, total]\n"
            "schemas:\n"
        ),
    ).replace(
        "      amount:\n",
        (
            "      page:\n"
            "        kind: property\n"
            "        $ref: '#/properties/generics/Page'\n"
            "      amount:\n"
        ),
    )
    project = EngineProject(
        workspace=VirtualWorkspace(
            files=[
                ir_file.model_copy(update={"content": generic_ir})
                if file.path == "dryv.ir.yaml"
                else file
                for file in project.workspace.files
            ]
        )
    )
    plan = plan_project(project)
    assert plan.success

    context = DemandDrivenContextProjector().project(
        project,
        plan,
        plan.artifacts[0],
        _schema_requirements(
            "schema.fields[].value.property.generic.value.fields[].name.raw",
            "schema.fields[].value.property.generic.value.fields[].type.items.name.raw",
            "schema.fields[].value.property.generic.value.fields[].type.kind",
            "schema.fields[].value.property.generic.value.fields[].type.target.name.pascal",
        ),
    )

    root = cast(dict[str, Any], context.root)
    generic = next(
        field["value"]["property"]["generic"]
        for field in root["schema"]["fields"]
        if field["value"]["property"]["generic"] is not None
    )
    assert generic["value"]["fields"] == [
        {
            "name": {"raw": "items"},
            "type": {"items": {"name": {"raw": "T"}}, "kind": "array"},
        },
        {
            "name": {"raw": "total"},
            "type": {"kind": "reference", "target": {"name": {"pascal": "Money"}}},
        },
    ]


def test_operation_output_generic_application_projects_name_target_and_arguments() -> None:
    project = _project()
    ir_file = next(file for file in project.workspace.files if file.path == "dryv.ir.yaml")
    assert isinstance(ir_file, TextFile)
    generic_ir = ir_file.content.replace(
        "schemas:\n",
        (
            "  generics:\n"
            "    Page:\n"
            "      kind: definition\n"
            "      group: { $ref: '#/groups/default' }\n"
            "      parameters: [{ name: T }]\n"
            "      value:\n"
            "        kind: object\n"
            "        fields:\n"
            "          items:\n"
            "            kind: array\n"
            "            items: { kind: parameter, name: T }\n"
            "        required: [items]\n"
            "    UserPage:\n"
            "      kind: application\n"
            "      group: { $ref: '#/groups/default' }\n"
            "      $ref: '#/properties/generics/Page'\n"
            "      arguments: [{ kind: reference, $ref: '#/schemas/UserRead' }]\n"
            "schemas:\n"
            "  UserRead:\n"
            "    group: { $ref: '#/groups/default' }\n"
            "    fields:\n"
            "      name: { kind: property, $ref: '#/properties/primitives/Money' }\n"
        ),
    ).replace(
        "groups:\n",
        (
            "operations:\n"
            "  GetPage:\n"
            "    group: { $ref: '#/groups/default' }\n"
            "    output:\n"
            "      value: { $ref: '#/properties/generics/UserPage' }\n"
            "groups:\n"
        ),
    )
    manifest_file = next(
        file for file in project.workspace.files if file.path == "packs/demo/dryv.pack.yaml"
    )
    assert isinstance(manifest_file, TextFile)
    manifest = manifest_file.content.replace(
        "templates:\n",
        "  operations:\n    subject: operation\n    scope: each\ntemplates:\n",
    ).replace(
        "  schema:\n",
        (
            "  operation:\n"
            "    $ref: '#/selections/operations'\n"
            "    output:\n"
            "      symbol: $(subject.name.pascal)\n"
            "  schema:\n"
        ),
    )
    template_file = TextFile(
        path="packs/demo/templates/{operation}/$(subject.name.kebab).txt.j2",
        content="{{ operation.output.value.property.generic.name.pascal }}",
    )
    project = EngineProject(
        workspace=VirtualWorkspace(
            files=[
                file.model_copy(update={"content": generic_ir})
                if file.path == "dryv.ir.yaml"
                else file.model_copy(update={"content": manifest})
                if file.path == "packs/demo/dryv.pack.yaml"
                else file
                for file in project.workspace.files
            ]
            + [template_file]
        )
    )
    plan = plan_project(project)
    assert plan.success
    artifact = next(item for item in plan.artifacts if item.workspace_path == "get-page.txt")
    requirements = validate_requirements(
        ContextRequirementSet(
            exact=tuple(
                ExactContextRequirement(path=path)
                for path in sorted(
                    (
                        "operation.output.value.property.generic.name.pascal",
                        "operation.output.value.property.generic.kind",
                        "operation.output.value.property.generic.target.name.pascal",
                        "operation.output.value.property.generic.arguments[].kind",
                        "operation.output.value.property.generic.arguments[].target.name.pascal",
                    )
                )
            )
        ),
        InvocationEnvelope(subject="operation", scope="each"),
    )
    context = DemandDrivenContextProjector().project(project, plan, artifact, requirements)
    root = cast(dict[str, Any], context.root)
    output = root["operation"]["output"]["value"]["property"]["generic"]
    assert output["name"]["pascal"] == "UserPage"
    assert output["kind"] == "application"
    assert output["target"]["name"]["pascal"] == "Page"
    assert output["arguments"] == [
        {"kind": "reference", "target": {"name": {"pascal": "UserRead"}}}
    ]


def _derived_schema_project() -> EngineProject:
    project = _project()
    ir_file = next(file for file in project.workspace.files if file.path == "dryv.ir.yaml")
    assert isinstance(ir_file, TextFile)
    derived_ir = ir_file.content.replace(
        "  Invoice:\n    group:\n      $ref: '#/groups/default'\n",
        (
            "  Base:\n"
            "    group:\n"
            "      $ref: '#/groups/default'\n"
            "    abstract: true\n"
            "    fields:\n"
            "      balance:\n"
            "        kind: property\n"
            "        $ref: '#/properties/primitives/Money'\n"
            "        tags: ['scheme:invoice.balance']\n"
            "  InvoiceSummary:\n"
            "    group:\n"
            "      $ref: '#/groups/default'\n"
            "    projection:\n"
            "      source:\n"
            "        $ref: '#/schemas/Invoice'\n"
            "      purpose: read\n"
            "      fields:\n"
            "        total:\n"
            "          from: amount\n"
            "          optional: true\n"
            "  Invoice:\n"
            "    group:\n"
            "      $ref: '#/groups/default'\n"
            "    extends:\n"
            "      $ref: '#/schemas/Base'\n"
        ),
    ).replace(
        "      amount:\n        kind: property\n",
        (
            "      amount:\n"
            "        kind: property\n"
            "        notes: [{ kind: usage, text: Use the invoiced amount. }]\n"
            "        roles: [money, listed]\n"
        ),
    )
    return project.model_copy(
        update={
            "workspace": VirtualWorkspace(
                files=[
                    TextFile(path=file.path, content=derived_ir)
                    if file.path == "dryv.ir.yaml"
                    else file
                    for file in project.workspace.files
                ]
            )
        }
    )


def _schema_context(project: EngineProject, name: str, *paths: str) -> dict[str, Any]:
    plan = plan_project(project)
    assert plan.success, plan
    artifact = next(
        item
        for item in plan.artifacts
        if any(subject.ref == f"#/schemas/{name}" for subject in item.represented_subjects)
    )
    context = DemandDrivenContextProjector().project(
        project, plan, artifact, _schema_requirements(*paths)
    )
    return cast(dict[str, Any], context.root["schema"])


def test_projector_resolves_inherited_effective_fields() -> None:
    schema = _schema_context(_derived_schema_project(), "Invoice", "schema.fields[].name.raw")

    assert schema["fields"] == [{"name": {"raw": "amount"}}, {"name": {"raw": "balance"}}]


def test_projector_resolves_projected_fields_and_source() -> None:
    schema = _schema_context(
        _derived_schema_project(),
        "InvoiceSummary",
        "schema.fields[].name.raw",
        "schema.fields[].optional",
        "schema.source.schema.name.raw",
        "schema.source.purpose",
        "schema.source.fields[].name.raw",
        "schema.source.fields[].source.raw",
    )

    assert schema["fields"] == [{"name": {"raw": "total"}, "optional": True}]
    assert schema["source"] == {
        "schema": {"name": {"raw": "Invoice"}},
        "purpose": "read",
        "fields": [{"name": {"raw": "total"}, "source": {"raw": "amount"}}],
    }


def test_projector_exposes_effective_schema_field_metadata() -> None:
    project = _derived_schema_project()
    paths = (
        "schema.fields[].name.raw",
        "schema.fields[].tags",
        "schema.fields[].notes[].kind",
        "schema.fields[].notes[].text",
    )
    explanation = {"kind": "usage", "text": "Use the invoiced amount."}
    assert _schema_context(project, "Invoice", *paths)["fields"] == [
        {"name": {"raw": "amount"}, "tags": [], "notes": [explanation]},
        {"name": {"raw": "balance"}, "tags": ["scheme:invoice.balance"], "notes": []},
    ]
    assert _schema_context(project, "InvoiceSummary", *paths)["fields"] == [
        {"name": {"raw": "total"}, "tags": [], "notes": [explanation]},
    ]


def test_projector_keeps_field_roles_on_inherited_and_projected_fields() -> None:
    project = _derived_schema_project()
    paths = ("schema.fields[].name.raw", "schema.fields[].roles")
    assert _schema_context(project, "Invoice", *paths)["fields"] == [
        {"name": {"raw": "amount"}, "roles": ["listed", "money"]},
        {"name": {"raw": "balance"}, "roles": []},
    ]
    assert _schema_context(project, "InvoiceSummary", *paths)["fields"] == [
        {"name": {"raw": "total"}, "roles": ["listed", "money"]},
    ]


def test_projector_materializes_missing_schema_source_as_null() -> None:
    schema = _schema_context(_project(), "Invoice", "schema.source.purpose")

    assert schema["source"] is None


def test_projector_exposes_sparse_field_storage_facts() -> None:
    project = _project()
    files = []
    for file in project.workspace.files:
        if file.path != "dryv.ir.yaml":
            files.append(file)
            continue
        assert isinstance(file, TextFile)
        files.append(
            TextFile(
                path=file.path,
                content=file.content.replace(
                    "  Invoice:\n    group:\n",
                    "  Invoice:\n"
                    "    facets:\n"
                    "      storage:\n"
                    "        primary_key: [amount]\n"
                    "    group:\n",
                ).replace(
                    "      amount:\n"
                    "        kind: property\n"
                    "        $ref: '#/properties/primitives/Money'\n",
                    "      amount:\n"
                    "        kind: property\n"
                    "        $ref: '#/properties/primitives/Money'\n"
                    "      tax:\n"
                    "        kind: property\n"
                    "        $ref: '#/properties/primitives/Money'\n",
                ),
            )
        )
    project = project.model_copy(update={"workspace": VirtualWorkspace(files=files)})

    schema = _schema_context(
        project,
        "Invoice",
        "schema.fields[].name.raw",
        "schema.fields[].storage.primary_key",
    )

    assert schema["fields"] == [
        {"name": {"raw": "amount"}, "storage": {"primary_key": True}},
        {"name": {"raw": "tax"}, "storage": {"primary_key": False}},
    ]


def test_operation_scope_projects_policy_value_target_and_query_alias() -> None:
    project = _project()
    ir_file = next(file for file in project.workspace.files if file.path == "dryv.ir.yaml")
    assert isinstance(ir_file, TextFile)
    scoped_ir = ir_file.content.replace(
        "groups:\n",
        """schemas:
  Invoice:
    group: { $ref: '#/groups/default' }
    fields:
      amount:
        kind: property
        $ref: '#/properties/primitives/Money'
  InvoiceQuery:
    group: { $ref: '#/groups/default' }
    projection:
      source: { $ref: '#/schemas/Invoice' }
      purpose: find
      fields:
        invoiceAmount:
          from: amount
          optional: true
"""
        + "groups:\n",
    ).replace(
        "themes:\n",
        """policies:
  CurrentUser:
    group: { $ref: '#/groups/default' }
    context:
      provides:
        tenantId: { $ref: '#/properties/primitives/Money' }
operations:
  ListInvoices:
    group: { $ref: '#/groups/default' }
    role: list
    input:
      schema: { $ref: '#/schemas/InvoiceQuery' }
    access:
      policies: [{ $ref: '#/policies/CurrentUser' }]
    scope:
      bindings:
        - target:
            $ref: '#/schemas/Invoice'
            field: amount
          source:
            policy: { $ref: '#/policies/CurrentUser' }
            name: tenantId
"""
        + "themes:\n",
    )
    manifest_file = next(
        file for file in project.workspace.files if file.path == "packs/demo/dryv.pack.yaml"
    )
    assert isinstance(manifest_file, TextFile)
    manifest = manifest_file.content.replace(
        "templates:\n",
        "  operations:\n    subject: operation\n    scope: each\ntemplates:\n",
    ).replace(
        "  schema:\n",
        (
            "  operation:\n"
            "    $ref: '#/selections/operations'\n"
            "    output:\n"
            "      symbol: $(subject.name.pascal)\n"
            "  schema:\n"
        ),
    )
    template = TextFile(
        path="packs/demo/templates/{operation}/$(subject.name.kebab).txt.j2",
        content=(
            "{{ operation.scope.bindings[0].target.schema.name.raw }}|"
            "{{ operation.scope.bindings[0].target.field.raw }}|"
            "{{ operation.scope.bindings[0].source.policy.name.raw }}|"
            "{{ operation.scope.bindings[0].source.name.raw }}|"
            "{{ operation.scope.bindings[0].source.value.property.primitive.kind }}|"
            "{{ operation.scope.client_fields[0].name.raw }}"
        ),
    )
    project = EngineProject(
        workspace=VirtualWorkspace(
            files=[
                file.model_copy(update={"content": scoped_ir})
                if file is ir_file
                else file.model_copy(update={"content": manifest})
                if file is manifest_file
                else file
                for file in project.workspace.files
            ]
            + [template]
        )
    )
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    artifact = next(item for item in plan.artifacts if item.workspace_path == "list-invoices.txt")
    paths = (
        "operation.scope.bindings[].target.schema.name.raw",
        "operation.scope.bindings[].target.field.raw",
        "operation.scope.bindings[].source.policy.name.raw",
        "operation.scope.bindings[].source.name.raw",
        "operation.scope.bindings[].source.value.property.primitive.kind",
        "operation.scope.client_fields[].name.raw",
    )
    requirements = validate_requirements(
        ContextRequirementSet(
            exact=tuple(ExactContextRequirement(path=path) for path in sorted(paths))
        ),
        InvocationEnvelope(subject="operation", scope="each"),
    )
    context = DemandDrivenContextProjector().project(project, plan, artifact, requirements)
    operation = cast(dict[str, Any], context.root["operation"])
    assert operation["scope"]["bindings"] == [
        {
            "target": {
                "schema": {"name": {"raw": "Invoice"}},
                "field": {"raw": "amount"},
            },
            "source": {
                "policy": {"name": {"raw": "CurrentUser"}},
                "name": {"raw": "tenantId"},
                "value": {"property": {"primitive": {"kind": "decimal"}}},
            },
        }
    ]
    assert operation["scope"]["client_fields"] == [{"name": {"raw": "invoiceAmount"}}]


def test_projector_omits_field_storage_without_effective_storage() -> None:
    schema = _schema_context(
        _project(),
        "Invoice",
        "schema.fields[].storage.primary_key",
    )

    assert schema["fields"] == [{"storage": None}]


def test_projector_exposes_json_text_of_literals_only_when_requested() -> None:
    project = _project()
    ir_file = next(file for file in project.workspace.files if file.path == "dryv.ir.yaml")
    assert isinstance(ir_file, TextFile)
    content = ir_file.content.replace(
        "schemas:\n",
        "    Note:\n"
        "      group:\n"
        "        $ref: '#/groups/default'\n"
        "      type: string\n"
        "      kind: text\n"
        "      pattern: { match: ['^\\d+\"$'] }\n"
        "schemas:\n",
    ).replace(
        "        $ref: '#/properties/primitives/Money'\n",
        "        $ref: '#/properties/primitives/Money'\n"
        "      note:\n"
        "        kind: property\n"
        "        $ref: '#/properties/primitives/Note'\n"
        "        default: 'say \"hi\"'\n",
    )
    project = EngineProject(
        workspace=VirtualWorkspace(
            files=[
                ir_file.model_copy(update={"content": content}) if file is ir_file else file
                for file in project.workspace.files
            ]
        )
    )
    plan = plan_project(project)
    assert plan.success, plan.diagnostics

    context = DemandDrivenContextProjector().project(
        project,
        plan,
        plan.artifacts[0],
        _schema_requirements(
            "schema.fields[].default.value_json",
            "schema.fields[].value.property.primitive.constraints.pattern.match_json",
        ),
    )

    root = cast(dict[str, Any], context.root)
    fields = cast(list[dict[str, Any]], root["schema"]["fields"])
    note = next(item for item in fields if item["default"] is not None)
    assert note["default"] == {"value_json": '"say \\"hi\\""'}
    assert note["value"]["property"]["primitive"]["constraints"]["pattern"] == {
        "match_json": ['"^\\\\d+\\"$"']
    }


def _with_pack_dependencies(
    runtime: dict[str, str], extra: dict[str, str] | None = None
) -> EngineProject:
    """The demo project, its pack declaring `runtime` and an optional second pack on the same unit."""
    project = _project()
    files = []
    for file in project.workspace.files:
        if isinstance(file, TextFile) and file.path == "packs/demo/dryv.pack.yaml":
            deps = "".join(f"    {name}: '{version}'\n" for name, version in runtime.items())
            file = file.model_copy(
                update={"content": file.content + f"dependencies:\n  runtime:\n{deps}"}
            )
        if isinstance(file, TextFile) and file.path == "dryv.yaml" and extra is not None:
            file = file.model_copy(
                update={
                    "content": file.content + "  tools:\n"
                    "    source: { $ref: '#/sources/packs/local', path: tools }\n"
                    "    destination: { $ref: '#/destinations/demo' }\n"
                }
            )
        files.append(file)
    if extra is not None:
        deps = "".join(f"    {name}: '{version}'\n" for name, version in extra.items())
        files.append(
            TextFile(
                path="packs/tools/dryv.pack.yaml",
                content=(
                    "version: dryv.pack/v1alpha1\nkey: tools\nsource: templates\n"
                    "info: { title: Tools, version: '1' }\n"
                    f"dependencies:\n  runtime:\n{deps}"
                ),
            )
        )
        files.append(TextFile(path="packs/tools/templates/TOOLS.md", content="tools"))
    return EngineProject(workspace=VirtualWorkspace(files=files))


def _unit(project: EngineProject) -> Any:
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    artifact = next(item for item in plan.artifacts if item.pack == "demo")
    paths = (
        "unit.dependencies.runtime[].name",
        "unit.dependencies.runtime[].version",
        "unit.destination",
    )
    requirements = validate_requirements(
        ContextRequirementSet(
            exact=tuple(ExactContextRequirement(path=path) for path in sorted(paths))
        ),
        InvocationEnvelope(subject="schema", scope="each"),
    )
    return (
        DemandDrivenContextProjector().project(project, plan, artifact, requirements).root["unit"]
    )


def test_unit_dependencies_merge_every_pack_on_the_destination() -> None:
    unit = _unit(
        _with_pack_dependencies(
            {"typeorm": "^0.3"}, {"reflect-metadata": "^0.2", "typeorm": "^0.3"}
        )
    )
    assert unit["destination"] == "demo"
    assert unit["dependencies"]["runtime"] == [
        {"name": "reflect-metadata", "version": "^0.2"},
        {"name": "typeorm", "version": "^0.3"},
    ]


def test_conflicting_unit_dependency_versions_fail() -> None:
    project = _with_pack_dependencies({"typeorm": "^0.3"}, {"typeorm": "^0.2"})
    with pytest.raises(ContextProjectionError, match="declared as"):
        _unit(project)


def test_persistence_field_retains_authored_name_and_exposes_sql_variant() -> None:
    ir = DryvIR(version="dryv.ir/v1alpha1", key="example", info=Info(title="Example", version="1"))
    field = field_plan(ir, "schemeId", SchemaField(kind="unknown"))

    assert field.name == field.column == "schemeId"
    assert field.column_snake == "scheme_id"


def test_text_normalization_reaches_bounded_pack_context_without_executing_validation() -> None:
    files: list[VirtualFile] = []
    for file in _project().workspace.files:
        if file.path == "dryv.ir.yaml":
            assert isinstance(file, TextFile)
            files.append(
                TextFile(
                    path=file.path,
                    content=file.content.replace(
                        "type: number\n      kind: decimal\n      precision: 12\n      scale: 2",
                        "type: string\n      kind: text\n      normalization: { trim: true }\n      length: { min: 1, max: 100 }",
                    ).replace("Money", "Name.allowEmpty"),
                )
            )
        else:
            files.append(file)
    project = EngineProject(workspace=VirtualWorkspace(files=files))
    plan = plan_project(project)
    assert plan.success
    requirements = validate_requirements(
        ContextRequirementSet(
            exact=(
                ExactContextRequirement(
                    path="schema.fields[].value.property.primitive.normalization.trim"
                ),
            )
        ),
        InvocationEnvelope(subject="schema", scope="each"),
    )
    context = DemandDrivenContextProjector().project(project, plan, plan.artifacts[0], requirements)
    assert context.root == {
        "schema": {
            "fields": [{"value": {"property": {"primitive": {"normalization": {"trim": True}}}}}]
        }
    }
