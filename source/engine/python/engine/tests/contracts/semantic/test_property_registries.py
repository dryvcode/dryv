from __future__ import annotations

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic import (
    ArrayTypeExpression,
    CompositeField,
    CompositeProperty,
    DryvIR,
    EnumMember,
    EnumProperty,
    GenericApplicationProperty,
    GenericDefinitionProperty,
    Info,
    LengthConstraint,
    LiteralProperty,
    NumberProperty,
    ObjectTypeExpression,
    PrimitivePropertyRef,
    Properties,
    PropertyDeprecation,
    RangeConstraint,
    RecordProperty,
    ReferenceTypeExpression,
    Schema,
    SchemaField,
    StringProperty,
    TemporalProperty,
    TemporalPropertyRef,
    TupleProperty,
    TypeExpression,
    TypeParameterDefinition,
    TypeParameterExpression,
    UnionProperty,
)
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from tests.support.ownership import TEST_GROUP, owner_groups


def reference(value: str) -> TypeExpression:
    return TypeExpression(root=ReferenceTypeExpression(ref=value))


def test_nine_property_registries_form_one_canonical_model() -> None:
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
                    )
                },
                required=["items"],
            )
        ),
    )
    properties = Properties(
        primitives={
            "Text": StringProperty(group=TEST_GROUP, type="string", kind="text"),
            "Count": NumberProperty(
                group=TEST_GROUP,
                type="number",
                kind="integer",
                range=RangeConstraint(min=0),
            ),
        },
        enums={
            "Status": EnumProperty(
                group=TEST_GROUP,
                ordered=True,
                values={
                    "pending": EnumMember(value="pending"),
                    "complete": EnumMember(value="complete"),
                },
            )
        },
        composites={
            "Named": CompositeProperty(
                group=TEST_GROUP,
                fields={
                    "name": CompositeField(
                        kind="property",
                        ref="#/properties/primitives/Text",
                    )
                },
            )
        },
        literals={"Enabled": LiteralProperty(group=TEST_GROUP, value="enabled")},
        unions={
            "TextOrEnabled": UnionProperty(
                group=TEST_GROUP,
                discriminant="variant",
                members={
                    "text": reference("#/properties/primitives/Text"),
                    "enabled": reference("#/properties/literals/Enabled"),
                },
            )
        },
        records={
            "Labels": RecordProperty(
                group=TEST_GROUP,
                keys=reference("#/properties/primitives/Text"),
                values=reference("#/properties/unions/TextOrEnabled"),
            )
        },
        tuples={
            "Pair": TupleProperty(
                group=TEST_GROUP,
                items=[
                    reference("#/properties/primitives/Text"),
                    reference("#/properties/literals/Enabled"),
                ],
            )
        },
        generics={
            "Page": page,
            "TextPage": GenericApplicationProperty(
                group=TEST_GROUP,
                target="#/properties/generics/Page",
                arguments=[reference("#/properties/primitives/Text")],
            ),
        },
        temporal={
            "CreatedAt": TemporalProperty(
                group=TEST_GROUP, kind="instant", precision="millisecond"
            ),
            "Window": TemporalProperty(
                group=TEST_GROUP,
                kind="interval",
                point=TemporalPropertyRef(ref="#/properties/temporal/CreatedAt"),
            ),
        },
    )
    ir = DryvIR(
        groups=owner_groups(),
        version="dryv.ir/v1alpha1",
        key="properties",
        info=Info(title="Properties", version="1"),
        properties=properties,
        schemas={
            "Example": Schema(
                group=TEST_GROUP,
                fields={
                    "name": SchemaField(
                        kind="property",
                        ref="#/properties/composites/Named",
                    ),
                    "status": SchemaField(
                        kind="property",
                        ref="#/properties/enums/Status",
                    ),
                    "union": SchemaField(
                        kind="property",
                        ref="#/properties/unions/TextOrEnabled",
                    ),
                    "record": SchemaField(
                        kind="property",
                        ref="#/properties/records/Labels",
                    ),
                    "tuple": SchemaField(
                        kind="property",
                        ref="#/properties/tuples/Pair",
                    ),
                    "page": SchemaField(
                        kind="property",
                        ref="#/properties/generics/TextPage",
                    ),
                    "createdAt": SchemaField(
                        kind="property",
                        ref="#/properties/temporal/CreatedAt",
                    ),
                    "unknown": SchemaField(kind="unknown"),
                    "dynamic": SchemaField(kind="dynamic"),
                },
            )
        },
    )

    result = validate_runtime_ir(ir)
    assert result.valid, result.diagnostics


def test_string_text_and_format_are_distinct_shapes() -> None:
    text = StringProperty(group=TEST_GROUP, kind="text", length=LengthConstraint(max=160))
    email = StringProperty(
        group=TEST_GROUP,
        kind="format",
        format="email",
        length=LengthConstraint(max=160),
    )

    assert text.model_dump(exclude_none=True)["kind"] == "text"
    assert email.format == "email"

    # Formats are a closed vocabulary; anything else is a text property with a pattern.
    with pytest.raises(ValidationError):
        StringProperty(
            group=TEST_GROUP,
            kind="format",
            format="company-account-code",  # type: ignore[arg-type]
        )
    with pytest.raises(ValidationError):
        StringProperty(group=TEST_GROUP, kind="text", format="email")
    with pytest.raises(ValidationError):
        StringProperty(group=TEST_GROUP, kind="format")
    with pytest.raises(ValidationError):
        StringProperty(
            group=TEST_GROUP,
            kind="format",
            format="uuid",
            length=LengthConstraint(exact=36),
        )


def test_number_kind_and_format_preserve_structural_and_helper_meaning() -> None:
    value = NumberProperty(
        group=TEST_GROUP,
        kind="integer",
        format="int32",
        bits=32,
        unsigned=False,
    )
    assert value.kind == "integer"
    assert value.format == "int32"

    decimal = NumberProperty(
        group=TEST_GROUP, kind="decimal", format="money", precision=12, scale=2
    )
    assert decimal.precision == 12
    assert decimal.scale == 2

    with pytest.raises(ValidationError):
        NumberProperty(group=TEST_GROUP, kind="decimal", precision=12)
    with pytest.raises(ValidationError):
        NumberProperty(group=TEST_GROUP, kind="float", bits=32)


def test_intrinsic_unknown_and_dynamic_are_not_recursive_type_expressions() -> None:
    with pytest.raises(ValidationError):
        TypeExpression.model_validate({"kind": "unknown"})
    with pytest.raises(ValidationError):
        TypeExpression.model_validate({"kind": "dynamic"})

    field_unknown = SchemaField(kind="unknown")
    field_dynamic = SchemaField(kind="dynamic")
    assert field_unknown.ref is None
    assert field_dynamic.ref is None


def test_record_key_must_be_string_or_number_primitive() -> None:
    ir = DryvIR(
        groups=owner_groups(),
        version="dryv.ir/v1alpha1",
        key="record-key",
        info=Info(title="Record key", version="1"),
        properties=Properties(
            primitives={"Text": StringProperty(group=TEST_GROUP, kind="text")},
            enums={"Status": EnumProperty(group=TEST_GROUP, values={"ok": EnumMember(value="ok")})},
            records={
                "Invalid": RecordProperty(
                    group=TEST_GROUP,
                    keys=reference("#/properties/enums/Status"),
                    values=reference("#/properties/primitives/Text"),
                )
            },
        ),
    )
    result = validate_runtime_ir(ir)
    assert not result.valid
    assert any(item.code == "ir.type.invalid_record_key" for item in result.diagnostics)


def test_generic_definition_cannot_be_used_as_a_field_without_application() -> None:
    generic = GenericDefinitionProperty(
        group=TEST_GROUP,
        parameters=[TypeParameterDefinition(name="T")],
        value=TypeExpression(root=TypeParameterExpression(name="T")),
    )
    ir = DryvIR(
        groups=owner_groups(),
        version="dryv.ir/v1alpha1",
        key="generic-field",
        info=Info(title="Generic field", version="1"),
        properties=Properties(generics={"Identity": generic}),
        schemas={
            "Example": Schema(
                group=TEST_GROUP,
                fields={
                    "value": SchemaField(
                        kind="property",
                        ref="#/properties/generics/Identity",
                    )
                },
            )
        },
    )

    result = validate_runtime_ir(ir)
    assert any(item.code == "ir.field.generic_unapplied" for item in result.diagnostics)


def test_deprecated_property_warns_and_removed_property_errors() -> None:
    replacement = StringProperty(group=TEST_GROUP, kind="text")
    deprecated = StringProperty(
        group=TEST_GROUP,
        kind="text",
        deprecated=PropertyDeprecation(
            since="2026-09-12",
            reason="use Current",
            replaced_by=PrimitivePropertyRef(ref="#/properties/primitives/Current"),
        ),
    )
    removed = StringProperty(
        group=TEST_GROUP,
        kind="text",
        deprecated=PropertyDeprecation(since="2026-09-12", reason="removed"),
        removed=True,
    )
    ir = DryvIR(
        groups=owner_groups(),
        version="dryv.ir/v1alpha1",
        key="lifecycle",
        info=Info(title="Lifecycle", version="1"),
        properties=Properties(
            primitives={"Current": replacement, "Legacy": deprecated, "Gone": removed}
        ),
        schemas={
            "Example": Schema(
                group=TEST_GROUP,
                fields={
                    "legacy": SchemaField(kind="property", ref="#/properties/primitives/Legacy"),
                    "gone": SchemaField(kind="property", ref="#/properties/primitives/Gone"),
                },
            )
        },
    )

    result = validate_runtime_ir(ir)
    assert not result.valid
    assert any(
        item.code == "ir.property.deprecated_reference" and item.severity == "warning"
        for item in result.diagnostics
    )
    assert any(
        item.code == "ir.property.removed_reference" and item.severity == "error"
        for item in result.diagnostics
    )
