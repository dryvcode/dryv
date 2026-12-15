from __future__ import annotations

from dryv.engine.contracts.semantic import (
    ArrayTypeExpression,
    CanonicalValue,
    DryvIR,
    GenericApplicationExpression,
    GenericApplicationProperty,
    GenericDefinitionProperty,
    Group,
    GroupRef,
    Info,
    NumberProperty,
    ObjectTypeExpression,
    PrimitiveType,
    PrimitiveTypeExpression,
    Properties,
    RangeConstraint,
    RecordProperty,
    ReferenceTypeExpression,
    Schema,
    SchemaField,
    StringProperty,
    TypeExpression,
    TypeParameterDefinition,
    TypeParameterExpression,
)
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from tests.support.ownership import TEST_GROUP, owner_groups


def primitive(name: PrimitiveType) -> TypeExpression:
    return TypeExpression(root=PrimitiveTypeExpression(name=name))


def reference(ref: str) -> TypeExpression:
    return TypeExpression(root=ReferenceTypeExpression(ref=ref))


def base_ir(
    *,
    groups: dict[str, Group] | None = None,
    properties: Properties | None = None,
    schemas: dict[str, Schema] | None = None,
) -> DryvIR:
    return DryvIR(
        version="dryv.ir/v1alpha1",
        key="types",
        info=Info(title="Types", version="1"),
        groups={**owner_groups(), **(groups or {})},
        properties=properties or Properties(),
        schemas=schemas or {},
    )


def test_validates_generic_definition_application_and_structured_default() -> None:
    page = GenericDefinitionProperty(
        group=TEST_GROUP,
        parameters=[TypeParameterDefinition(name="T")],
        value=TypeExpression(
            root=ObjectTypeExpression(
                fields={
                    "items": TypeExpression(
                        root=ArrayTypeExpression(
                            items=TypeExpression(root=TypeParameterExpression(name="T"))
                        )
                    ),
                    "total": primitive("number"),
                },
                required=["items", "total"],
            )
        ),
    )
    ticket_page = GenericApplicationProperty(
        group=TEST_GROUP,
        target="#/properties/generics/Page",
        arguments=[reference("#/schemas/Ticket")],
    )
    metadata = RecordProperty(
        group=TEST_GROUP,
        keys=primitive("string"),
        values=primitive("string"),
    )
    ticket = Schema(
        group=TEST_GROUP,
        fields={
            "id": SchemaField(
                kind="property",
                ref="#/properties/primitives/text",
            ),
            "metadata": SchemaField(
                kind="property",
                ref="#/properties/records/Metadata",
                optional=True,
                default=CanonicalValue.model_validate({"source": "dryv", "count": "1"}),
            ),
        },
    )
    ir = base_ir(
        properties=Properties(
            primitives={"text": StringProperty(group=TEST_GROUP, kind="text")},
            records={"Metadata": metadata},
            generics={"Page": page, "TicketPage": ticket_page},
        ),
        schemas={"Ticket": ticket},
    )

    result = validate_runtime_ir(ir)

    assert result.valid is True, result.diagnostics


def test_rejects_generic_application_wrong_arity_with_canonical_path() -> None:
    page = GenericDefinitionProperty(
        group=TEST_GROUP,
        parameters=[TypeParameterDefinition(name="T")],
        value=TypeExpression(root=TypeParameterExpression(name="T")),
    )
    search = GenericApplicationProperty(
        group=TEST_GROUP,
        target="#/properties/generics/Page",
        arguments=[primitive("string"), primitive("string")],
    )
    ir = base_ir(properties=Properties(generics={"Page": page, "Search": search}))

    result = validate_runtime_ir(ir)
    diagnostic = next(item for item in result.diagnostics if item.code == "ir.type.generic_arity")

    assert diagnostic.path == "#/properties/generics/Search/arguments"


def test_rejects_unbound_type_parameter() -> None:
    broken = GenericDefinitionProperty(
        group=TEST_GROUP,
        parameters=[TypeParameterDefinition(name="X")],
        value=TypeExpression(root=TypeParameterExpression(name="T")),
    )
    result = validate_runtime_ir(base_ir(properties=Properties(generics={"Broken": broken})))
    assert any(item.code == "ir.type.unbound_parameter" for item in result.diagnostics)
    assert any(
        item.path == "#/properties/generics/Broken/value/name" for item in result.diagnostics
    )


def test_rejects_invalid_record_key_type() -> None:
    invalid = RecordProperty(
        group=TEST_GROUP,
        keys=TypeExpression(root=ArrayTypeExpression(items=primitive("string"))),
        values=primitive("string"),
    )
    result = validate_runtime_ir(base_ir(properties=Properties(records={"Invalid": invalid})))
    assert any(item.code == "ir.type.invalid_record_key" for item in result.diagnostics)


def test_default_must_conform_to_declared_type() -> None:
    properties = Properties(
        primitives={
            "positive": NumberProperty(
                group=TEST_GROUP,
                kind="integer",
                range=RangeConstraint(min=0),
            )
        }
    )
    ticket = Schema(
        group=TEST_GROUP,
        fields={
            "count": SchemaField(
                kind="property",
                ref="#/properties/primitives/positive",
                default=CanonicalValue(root=-1),
            )
        },
    )
    result = validate_runtime_ir(base_ir(properties=properties, schemas={"Ticket": ticket}))
    diagnostic = next(
        item for item in result.diagnostics if item.code == "ir.default.type_mismatch"
    )
    assert diagnostic.path == "#/schemas/Ticket/fields/count/default"


def test_guarded_recursive_generic_is_valid() -> None:
    tree = GenericDefinitionProperty(
        group=TEST_GROUP,
        parameters=[TypeParameterDefinition(name="T")],
        value=TypeExpression(
            root=ObjectTypeExpression(
                fields={
                    "value": TypeExpression(root=TypeParameterExpression(name="T")),
                    "children": TypeExpression(
                        root=ArrayTypeExpression(
                            items=TypeExpression(
                                root=GenericApplicationExpression(
                                    target="#/properties/generics/Tree",
                                    arguments=[
                                        TypeExpression(root=TypeParameterExpression(name="T"))
                                    ],
                                )
                            )
                        )
                    ),
                },
                required=["value", "children"],
            )
        ),
    )
    result = validate_runtime_ir(base_ir(properties=Properties(generics={"Tree": tree})))
    assert not any(item.code == "ir.type.unproductive_cycle" for item in result.diagnostics)


def test_direct_generic_cycle_is_rejected() -> None:
    loop = GenericDefinitionProperty(
        group=TEST_GROUP,
        parameters=[TypeParameterDefinition(name="T")],
        value=TypeExpression(
            root=GenericApplicationExpression(
                target="#/properties/generics/Loop",
                arguments=[TypeExpression(root=TypeParameterExpression(name="T"))],
            )
        ),
    )
    result = validate_runtime_ir(base_ir(properties=Properties(generics={"Loop": loop})))
    assert any(item.code == "ir.type.unproductive_cycle" for item in result.diagnostics)


def test_runtime_checks_direct_behavior_value_refs() -> None:
    unresolved = {"$ref": "#/schemas/Missing"}
    ir = DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "paths",
            "info": {"title": "Paths", "version": "1"},
            "groups": {"test": {}},
            "failures": {
                "Failure": {
                    "group": {"$ref": "#/groups/test"},
                    "code": "failure",
                    "payload": {"kind": "reference", "$ref": "#/schemas/Missing"},
                }
            },
            "events": {
                "Event": {
                    "delivery": "at-least-once",
                    "group": {"$ref": "#/groups/test"},
                    "payload": unresolved,
                }
            },
            "operations": {
                "Operation": {
                    "group": {"$ref": "#/groups/test"},
                    "input": {"fields": [{"name": "value", "value": unresolved}]},
                    "output": {"value": unresolved},
                }
            },
            "workflows": {
                "Workflow": {
                    "group": {"$ref": "#/groups/test"},
                    "inputs": [{"value": unresolved}],
                    "outputs": [{"value": unresolved}],
                    "output_bindings": [
                        {
                            "target": {
                                "$ref": "#/workflows/Workflow",
                                "direction": "output",
                                "index": 0,
                            },
                            "source": {
                                "kind": "workflow-input",
                                "port": {
                                    "$ref": "#/workflows/Workflow",
                                    "direction": "input",
                                    "index": 0,
                                },
                            },
                        }
                    ],
                    "start": {"$ref": "#/workflows/Workflow", "step": "wait"},
                    "steps": {
                        "wait": {
                            "kind": "wait",
                            "event": {"$ref": "#/events/Event"},
                        }
                    },
                }
            },
        }
    )
    paths = {item.path for item in validate_runtime_ir(ir).diagnostics}

    assert "#/failures/Failure/payload/$ref" in paths
    assert "#/events/Event/payload" in paths
    assert "#/operations/Operation/input/fields/0/value" in paths
    assert "#/operations/Operation/output/value" in paths
    assert "#/workflows/Workflow/inputs/0/value" in paths
    assert "#/workflows/Workflow/outputs/0/value" in paths


def test_runtime_rejects_missing_and_cyclic_group_relationships() -> None:
    users = GroupRef(ref="#/groups/users")
    missing = base_ir(
        properties=Properties(primitives={"identifier": StringProperty(group=users, kind="text")})
    )
    cyclic = base_ir(
        groups={
            "first": Group(parent=GroupRef(ref="#/groups/second")),
            "second": Group(parent=GroupRef(ref="#/groups/first")),
        }
    )
    missing_result = validate_runtime_ir(missing)
    cyclic_result = validate_runtime_ir(cyclic)
    assert any(item.code == "ir.group.unresolved_reference" for item in missing_result.diagnostics)
    assert any(item.code == "ir.group.cycle" for item in cyclic_result.diagnostics)
