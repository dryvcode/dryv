from __future__ import annotations

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic import (
    FieldSource,
    FieldSourceBinding,
    OperationPortRef,
    Related,
    Relation,
    SchemaField,
    SchemaFieldRef,
    SourceFieldInput,
    SourceValueInput,
)


def field_ref(schema: str, field: str) -> SchemaFieldRef:
    return SchemaFieldRef(ref=f"#/schemas/{schema}", field=field)


def port(operation: str, direction: str, field: str | None = None) -> OperationPortRef:
    reference: dict[str, str] = {"$ref": f"#/operations/{operation}", "direction": direction}
    if field is not None:
        reference["field"] = field
    return OperationPortRef.model_validate(reference)


def test_effective_schema_field_reference_is_not_a_physical_pointer() -> None:
    reference = field_ref("customers.Customer", "id")
    assert reference.model_dump(mode="json", by_alias=True) == {
        "$ref": "#/schemas/customers.Customer",
        "field": "id",
    }
    with pytest.raises(ValidationError):
        SchemaFieldRef.model_validate(
            {"$ref": "#/schemas/customers.Customer/fields/id", "field": "id"}
        )


def test_relation_and_related_have_fixed_semantic_shapes() -> None:
    relation = Relation(
        target=field_ref("customers.Customer", "id"),
        cardinality="many-to-one",
        on_delete="restrict",
        on_update="cascade",
    )
    related = Related(
        via=field_ref("orders.Order", "customerId"),
        inverse=field_ref("customers.Customer", "orders"),
    )
    assert relation.target.field == "id"
    assert related.via.field == "customerId"


def test_relation_belongs_to_value_field_and_related_to_schema_field() -> None:
    SchemaField(
        kind="property",
        ref="#/properties/primitives/orders.CustomerId",
        relation=Relation(
            target=field_ref("customers.Customer", "id"),
            cardinality="many-to-one",
        ),
    )
    SchemaField(
        kind="schema",
        ref="#/schemas/customers.Customer",
        related=Related(via=field_ref("orders.Order", "customerId")),
    )
    with pytest.raises(ValidationError):
        SchemaField(
            kind="schema",
            ref="#/schemas/customers.Customer",
            relation=Relation(
                target=field_ref("customers.Customer", "id"),
                cardinality="many-to-one",
            ),
        )


def test_field_sources_bind_explicit_operation_ports() -> None:
    field = SchemaField(
        kind="property",
        ref="#/properties/primitives/orders.CustomerId",
        sources={
            "list": FieldSource(
                purpose="options",
                output=port("customers.ListCustomers", "output"),
            ),
            "current": FieldSource(
                purpose="resolve",
                output=port("customers.GetCustomer", "output"),
                inputs=[
                    FieldSourceBinding(
                        target=port("customers.GetCustomer", "input", "id"),
                        source=SourceValueInput(),
                    ),
                    FieldSourceBinding(
                        target=port("customers.GetCustomer", "input", "tenantId"),
                        source=SourceFieldInput(value=field_ref("orders.Order", "tenantId")),
                    ),
                ],
            ),
        },
    )
    assert field.sources is not None
    assert field.sources["current"].inputs is not None
    assert field.sources["current"].inputs[0].source.kind == "value"
    assert field.sources["current"].output.direction == "output"
