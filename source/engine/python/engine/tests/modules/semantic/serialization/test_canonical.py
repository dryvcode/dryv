from __future__ import annotations

from dryv.engine.contracts.semantic import (
    DryvIR,
    Info,
    LiteralProperty,
    PrimitiveType,
    PrimitiveTypeExpression,
    Properties,
    TypeExpression,
    UnionProperty,
)
from dryv.engine.modules.semantic.serialization import canonical_ir_json, semantic_ir_digest
from tests.support.ownership import TEST_GROUP, owner_groups


def primitive(name: PrimitiveType) -> TypeExpression:
    return TypeExpression(root=PrimitiveTypeExpression(name=name))


def document(members: dict[str, TypeExpression]) -> DryvIR:
    return DryvIR(
        groups=owner_groups(),
        version="dryv.ir/v1alpha1",
        key="deterministic",
        info=Info(title="Deterministic", version="1"),
        properties=Properties(
            unions={
                "Choice": UnionProperty(
                    group=TEST_GROUP,
                    discriminant="variant",
                    members=members,
                )
            }
        ),
    )


def test_union_member_insertion_order_does_not_change_canonical_identity() -> None:
    string = primitive("string")
    number = primitive("number")
    first = document({"text": string, "number": number})
    second = document({"number": number, "text": string})

    assert canonical_ir_json(first) == canonical_ir_json(second)
    assert semantic_ir_digest(first) == semantic_ir_digest(second)
    assert semantic_ir_digest(first).startswith("sha256:")


def test_registry_insertion_order_does_not_change_semantic_identity() -> None:
    first = DryvIR(
        groups=owner_groups(),
        version="dryv.ir/v1alpha1",
        key="order",
        info=Info(title="Order", version="1"),
        properties=Properties(
            literals={
                "Alpha": LiteralProperty(group=TEST_GROUP, value="alpha"),
                "Beta": LiteralProperty(group=TEST_GROUP, value="beta"),
            }
        ),
    )
    second = DryvIR(
        groups=owner_groups(),
        version="dryv.ir/v1alpha1",
        key="order",
        info=Info(title="Order", version="1"),
        properties=Properties(
            literals={
                "Beta": LiteralProperty(group=TEST_GROUP, value="beta"),
                "Alpha": LiteralProperty(group=TEST_GROUP, value="alpha"),
            }
        ),
    )

    assert canonical_ir_json(first) == canonical_ir_json(second)
    assert semantic_ir_digest(first) == semantic_ir_digest(second)
