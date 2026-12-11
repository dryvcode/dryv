from __future__ import annotations

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic import (
    CompositeField,
    CompositeProperty,
    DryvIR,
    EnumMember,
    EnumProperty,
    Group,
    GroupRef,
    Info,
    LiteralProperty,
    Properties,
    ReferenceTypeExpression,
    Schema,
    SchemaField,
    SchemaRef,
    StringProperty,
)
from tests.support.ownership import TEST_GROUP, owner_groups


def test_enum_members_keep_symbolic_key_and_scalar_value() -> None:
    priority = EnumProperty(
        group=TEST_GROUP, values={"normal": EnumMember(value=10), "urgent": EnumMember(value=20)}
    )
    assert priority.values["urgent"].value == 20


@pytest.mark.parametrize(
    "key", ["", "in-progress", "with space", "1st", "-pending", ".pending", "$pending"]
)
def test_enum_rejects_invalid_canonical_member_keys(key: str) -> None:
    with pytest.raises(ValidationError, match="invalid enum member key"):
        EnumProperty(group=TEST_GROUP, values={key: EnumMember(value="in-progress")})


def test_canonical_enum_requires_a_member_mapping() -> None:
    with pytest.raises(ValidationError, match="valid dictionary"):
        EnumProperty.model_validate({"group": TEST_GROUP, "values": ["active"]})


def test_schema_has_at_most_one_direct_parent_reference() -> None:
    schema = Schema(
        group=TEST_GROUP,
        extends=SchemaRef(ref="#/schemas/BaseRecord"),
        fields={
            "id": SchemaField(
                kind="property",
                ref="#/properties/primitives/id",
            )
        },
    )
    assert schema.extends == SchemaRef(ref="#/schemas/BaseRecord")


def test_reference_type_rejects_wrong_registry() -> None:
    with pytest.raises(ValidationError):
        SchemaRef(ref="#/events/UserCreated")
    with pytest.raises(ValidationError):
        ReferenceTypeExpression(ref="#/events/UserCreated")


def test_ir_root_uses_typed_registries() -> None:
    base_record = Schema(
        group=TEST_GROUP,
        abstract=True,
        fields={
            "id": SchemaField(
                kind="property",
                ref="#/properties/primitives/id",
            )
        },
    )
    ir = DryvIR(
        version="dryv.ir/v1alpha1",
        key="example",
        info=Info(title="Example", version="v1"),
        groups={**owner_groups(), "shared": Group(description="Shared foundations")},
        properties=Properties(primitives={"id": StringProperty(group=TEST_GROUP, kind="text")}),
        schemas={"BaseRecord": base_record},
    )
    assert ir.schemas["BaseRecord"].abstract is True


def test_groups_are_hierarchical_and_own_reusable_properties() -> None:
    users = GroupRef(ref="#/groups/users")
    ir = DryvIR(
        version="dryv.ir/v1alpha1",
        key="grouped",
        info=Info(title="Grouped", version="1"),
        groups={
            **owner_groups(),
            "platform": Group(),
            "users": Group(parent=GroupRef(ref="#/groups/platform")),
        },
        properties=Properties(
            primitives={"identifier": StringProperty(group=users, kind="text")},
            enums={
                "role": EnumProperty(group=users, values={"member": EnumMember(value="member")})
            },
            composites={
                "profile": CompositeProperty(
                    group=users,
                    fields={
                        "id": CompositeField(
                            kind="property",
                            ref="#/properties/primitives/identifier",
                        )
                    },
                )
            },
            literals={"active": LiteralProperty(group=users, value="active")},
        ),
    )
    dumped = ir.model_dump(mode="json", by_alias=True, exclude_none=True)
    assert dumped["groups"]["users"]["parent"] == {"$ref": "#/groups/platform"}
    assert dumped["properties"]["enums"]["role"]["group"] == {"$ref": "#/groups/users"}
    assert dumped["properties"]["literals"]["active"]["group"] == {"$ref": "#/groups/users"}
    assert dumped["properties"]["composites"]["profile"]["fields"] == {
        "id": {
            "kind": "property",
            "$ref": "#/properties/primitives/identifier",
        }
    }


def test_noncanonical_types_registry_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Properties.model_validate({"types": {}})
