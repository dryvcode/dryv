from __future__ import annotations

from dryv.engine.contracts.semantic import (
    DryvIR,
    EventRef,
    InvokePart,
    Operation,
    OperationInput,
    OperationInputBinding,
    OperationOutput,
    OperationPortRef,
    OperationRef,
    PresentPart,
    PresentSource,
    Schema,
    SchemaField,
    SchemaRef,
    ViewContextRef,
    WaitStep,
    Workflow,
    WorkflowStepRef,
)
from dryv.engine.modules.generation.planning.models import SubjectIdentity
from dryv.engine.modules.generation.planning.resolution.references import semantic_references
from dryv.engine.modules.generation.planning.selection import IndexedSemanticSubject
from tests.support.ownership import TEST_GROUP


def test_operation_value_ports_produce_typed_semantic_references() -> None:
    operation = IndexedSemanticSubject(
        identity=SubjectIdentity(subject="operation", ref="#/operations/CreateUser"),
        item=Operation(
            group=TEST_GROUP,
            input=OperationInput(schema_=SchemaRef(ref="#/schemas/CreateUserRequest")),
            output=OperationOutput(value=SchemaRef(ref="#/schemas/User")),
        ),
    )

    assert semantic_references(operation) == (
        SubjectIdentity(subject="schema", ref="#/schemas/CreateUserRequest"),
        SubjectIdentity(subject="schema", ref="#/schemas/User"),
    )


def test_schema_field_reference_is_resolved_without_serialized_ref_walking() -> None:
    schema = IndexedSemanticSubject(
        identity=SubjectIdentity(subject="schema", ref="#/schemas/Node"),
        item=Schema(
            group=TEST_GROUP,
            fields={
                "parent": SchemaField(
                    kind="schema",
                    ref="#/schemas/Node",
                    optional=True,
                )
            },
        ),
    )

    assert semantic_references(schema) == (SubjectIdentity(subject="schema", ref="#/schemas/Node"),)


def test_workflow_start_and_step_refs_are_extracted_typed() -> None:
    workflow = IndexedSemanticSubject(
        identity=SubjectIdentity(subject="workflow", ref="#/workflows/Main"),
        item=Workflow(
            group=TEST_GROUP,
            start=WorkflowStepRef(ref="#/workflows/Bootstrap", step="begin"),
            steps={"wait": WaitStep(event=EventRef(ref="#/events/Ready"))},
        ),
    )

    assert semantic_references(workflow) == (
        SubjectIdentity(subject="event", ref="#/events/Ready"),
        SubjectIdentity(subject="workflow", ref="#/workflows/Bootstrap"),
    )


def test_view_part_context_refs_are_extracted_without_serialization() -> None:
    part = IndexedSemanticSubject(
        identity=SubjectIdentity(
            subject="view.part",
            ref="#/views/Form",
            part="submit",
        ),
        item=InvokePart(
            operation=OperationRef(ref="#/operations/Save"),
            context=[
                OperationInputBinding(
                    target=OperationPortRef(
                        ref="#/operations/Save",
                        direction="input",
                        field="user",
                    ),
                    source=ViewContextRef(ref="#/views/Form", context="user"),
                )
            ],
        ),
    )

    assert semantic_references(part) == (
        SubjectIdentity(subject="operation", ref="#/operations/Save"),
        SubjectIdentity(subject="view", ref="#/views/Form"),
    )


def test_present_part_context_refs_are_extracted_like_invoke_bindings() -> None:
    part = IndexedSemanticSubject(
        identity=SubjectIdentity(subject="view.part", ref="#/views/Detail", part="shown"),
        item=PresentPart(
            source=PresentSource(
                port=OperationPortRef(ref="#/operations/Find", direction="output"),
            ),
            context=[
                OperationInputBinding(
                    target=OperationPortRef(
                        ref="#/operations/Find",
                        direction="input",
                        field="id",
                    ),
                    source=ViewContextRef(ref="#/views/Detail", context="id"),
                )
            ],
        ),
    )

    assert semantic_references(part) == (
        SubjectIdentity(subject="operation", ref="#/operations/Find"),
        SubjectIdentity(subject="view", ref="#/views/Detail"),
    )


def test_projection_references_what_its_copied_fields_reference() -> None:
    ir = DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "demo",
            "info": {"title": "Demo", "version": "1"},
            "groups": {"core": {}},
            "schemas": {
                "Address": {"group": {"$ref": "#/groups/core"}},
                "User": {
                    "group": {"$ref": "#/groups/core"},
                    "fields": {
                        "home": {"kind": "schema", "$ref": "#/schemas/Address"},
                        "work": {"kind": "schema", "$ref": "#/schemas/Address"},
                    },
                },
                "UserSummary": {
                    "group": {"$ref": "#/groups/core"},
                    "projection": {
                        "source": {"$ref": "#/schemas/User"},
                        "purpose": "read",
                        "fields": {"home": {"from": "home"}},
                    },
                },
            },
        }
    )
    summary = IndexedSemanticSubject(
        identity=SubjectIdentity(subject="schema", ref="#/schemas/UserSummary"),
        item=ir.schemas["UserSummary"],
    )

    assert semantic_references(summary, ir) == (
        SubjectIdentity(subject="schema", ref="#/schemas/Address"),
    )
    assert semantic_references(summary) == (
        SubjectIdentity(subject="schema", ref="#/schemas/User"),
    )


def test_inherited_fields_reference_what_they_reference() -> None:
    ir = DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "demo",
            "info": {"title": "Demo", "version": "1"},
            "groups": {"core": {}},
            "schemas": {
                "Address": {"group": {"$ref": "#/groups/core"}},
                "BaseQuery": {
                    "group": {"$ref": "#/groups/core"},
                    "abstract": True,
                    "fields": {"near": {"kind": "schema", "$ref": "#/schemas/Address"}},
                },
                "UserQuery": {
                    "group": {"$ref": "#/groups/core"},
                    "extends": {"$ref": "#/schemas/BaseQuery"},
                },
            },
        }
    )
    query = IndexedSemanticSubject(
        identity=SubjectIdentity(subject="schema", ref="#/schemas/UserQuery"),
        item=ir.schemas["UserQuery"],
    )

    # Templates render inherited fields, so their references must be planned imports.
    assert SubjectIdentity(subject="schema", ref="#/schemas/Address") in semantic_references(
        query, ir
    )


def test_view_parts_reference_the_values_they_show_and_fill() -> None:
    import yaml

    from tests.support.paths import FIXTURES_ROOT

    ir = DryvIR.model_validate(
        yaml.safe_load((FIXTURES_ROOT / "ir" / "flagship.ir.yaml").read_text())
    )
    name, view = next(iter(ir.views.items()))
    subject = IndexedSemanticSubject(
        identity=SubjectIdentity(subject="view", ref=f"#/views/{name}"), item=view
    )
    without_ir = set(semantic_references(subject))
    with_ir = set(semantic_references(subject, ir))
    schemas = {item.ref for item in with_ir - without_ir if item.subject == "schema"}
    assert schemas, "collect and present parts should reference their port values"
