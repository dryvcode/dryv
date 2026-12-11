from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic import CanonicalValue, DryvIR
from dryv.engine.modules.semantic.invariant_forms import InvariantForm, invariant_form
from dryv.engine.modules.semantic.schemas import effective_invariants
from dryv.engine.modules.semantic.validation import validate_runtime_ir

_GROUP = {"$ref": "#/groups/core"}


def _value(*path: str) -> dict[str, Any]:
    return {"context": "value", "path": list(path)}


def _ir(
    *,
    rule: dict[str, Any],
    extra_schemas: dict[str, Any] | None = None,
) -> DryvIR:
    return DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "demo",
            "info": {"title": "Demo", "version": "1"},
            "groups": {"core": {}},
            "properties": {
                "primitives": {
                    "Count": {"group": _GROUP, "type": "number", "kind": "integer"},
                    "Label": {"group": _GROUP, "type": "string", "kind": "text"},
                }
            },
            "expressions": {"core.Rule": {"group": _GROUP, "value": rule}},
            "schemas": {
                "CartItem": {
                    "group": _GROUP,
                    "fields": {
                        "quantity": {"kind": "property", "$ref": "#/properties/primitives/Count"},
                        "label": {"kind": "property", "$ref": "#/properties/primitives/Label"},
                    },
                    "invariants": [
                        {
                            "name": "quantityPositive",
                            "rule": {"$ref": "#/expressions/core.Rule"},
                            "message": "Quantity must be positive",
                        }
                    ],
                },
                **(extra_schemas or {}),
            },
        }
    )


_POSITIVE = {
    "operator": "greater-than",
    "left": _value("quantity"),
    "right": {"value": 0},
}


def _codes(ir: DryvIR) -> set[str]:
    return {item.code for item in validate_runtime_ir(ir).diagnostics}


def test_valid_schema_invariant_passes() -> None:
    assert validate_runtime_ir(_ir(rule=_POSITIVE)).valid


def test_invariant_must_reference_real_fields() -> None:
    rule = {**_POSITIVE, "left": _value("missing")}
    assert "ir.schema.invariant_unresolved_field" in _codes(_ir(rule=rule))


def test_invariant_may_only_read_the_value_context() -> None:
    rule = {**_POSITIVE, "left": {"context": "request", "path": ["quantity"]}}
    assert "ir.schema.invariant_unknown_context" in _codes(_ir(rule=rule))


def test_invariant_must_be_boolean() -> None:
    rule = {"operator": "add", "values": [_value("quantity"), {"value": 1}]}
    assert "ir.schema.invariant_type_mismatch" in _codes(_ir(rule=rule))


def test_invariant_names_are_unique() -> None:
    with pytest.raises(ValidationError, match="unique"):
        DryvIR.model_validate(
            {
                **_ir(rule=_POSITIVE).model_dump(by_alias=True, exclude_none=True),
                "schemas": {
                    "CartItem": {
                        "group": _GROUP,
                        "invariants": [
                            {"name": "same", "rule": {"$ref": "#/expressions/core.Rule"}},
                            {"name": "same", "rule": {"$ref": "#/expressions/core.Rule"}},
                        ],
                    }
                },
            }
        )


def test_extends_inherits_and_projection_carries_only_covered_invariants() -> None:
    ir = _ir(
        rule=_POSITIVE,
        extra_schemas={
            "BulkItem": {"group": _GROUP, "extends": {"$ref": "#/schemas/CartItem"}},
            "WithQuantity": {
                "group": _GROUP,
                "projection": {
                    "source": {"$ref": "#/schemas/CartItem"},
                    "purpose": "create",
                    "fields": {"quantity": {"from": "quantity"}},
                },
            },
            "LabelOnly": {
                "group": _GROUP,
                "projection": {
                    "source": {"$ref": "#/schemas/CartItem"},
                    "purpose": "read",
                    "fields": {"label": {"from": "label"}},
                },
            },
        },
    )

    assert validate_runtime_ir(ir).valid
    assert [item.name for item in effective_invariants(ir, "BulkItem")] == ["quantityPositive"]
    assert [item.name for item in effective_invariants(ir, "WithQuantity")] == ["quantityPositive"]
    assert effective_invariants(ir, "LabelOnly") == ()


def _form(rule: dict[str, Any]) -> InvariantForm:
    ir = _ir(rule=rule)
    return invariant_form(ir, ir.schemas["CartItem"].invariants[0].rule)  # type: ignore[index]


def test_simple_comparison_has_a_comparison_form() -> None:
    form = _form(_POSITIVE)
    assert form.kind == "comparison"
    [comparison] = form.comparisons
    assert (comparison.left.kind, comparison.left.field) == ("field", "quantity")
    assert comparison.operator == "greater-than"
    assert (comparison.right.kind, comparison.right.value) == ("literal", CanonicalValue(0))


def test_logical_and_of_comparisons_is_an_all_form() -> None:
    form = _form({"operator": "and", "values": [_POSITIVE, _POSITIVE]})
    assert form.kind == "all"
    assert len(form.comparisons) == 2


def test_arithmetic_over_fields_and_literals_stays_simple() -> None:
    product = {"operator": "multiply", "values": [_value("quantity"), {"value": 2}]}
    form = _form({"operator": "equal", "left": _value("quantity"), "right": product})
    [comparison] = form.comparisons
    assert comparison.right.kind == "arithmetic"
    assert comparison.right.operator == "multiply"
    assert [term.kind for term in comparison.right.terms] == ["field", "literal"]


def test_anything_deeper_than_two_levels_is_opaque() -> None:
    assert _form({"operator": "not", "value": _POSITIVE}).kind == "opaque"
    three = {
        "operator": "or",
        "values": [
            {
                "operator": "and",
                "values": [{"operator": "or", "values": [_POSITIVE, _POSITIVE]}, _POSITIVE],
            },
            _POSITIVE,
        ],
    }
    assert _form(three).kind == "opaque"


def test_a_two_level_rule_has_a_bounded_form_with_groups() -> None:
    """Exactly one of several keys is any-of-all; at most one is all-of-any. Neither is opaque any more."""
    any_of_all = _form(
        {
            "operator": "or",
            "values": [
                {"operator": "and", "values": [_POSITIVE, _POSITIVE, _POSITIVE]},
                {"operator": "and", "values": [_POSITIVE, _POSITIVE, _POSITIVE]},
                {"operator": "and", "values": [_POSITIVE, _POSITIVE, _POSITIVE]},
                {"operator": "and", "values": [_POSITIVE, _POSITIVE, _POSITIVE]},
            ],
        }
    )
    assert any_of_all.kind == "any-of-all"
    assert [len(group) for group in any_of_all.groups] == [3, 3, 3, 3]
    all_of_any = _form(
        {
            "operator": "and",
            "values": [{"operator": "or", "values": [_POSITIVE, _POSITIVE]}, _POSITIVE],
        }
    )
    assert all_of_any.kind == "all-of-any"
    assert [len(group) for group in all_of_any.groups] == [2, 1]


def _with_storage_index_predicate(ir: DryvIR, rule: dict[str, Any]) -> DryvIR:
    data = ir.model_dump(by_alias=True, exclude_none=True)
    data["expressions"]["core.Rule"]["value"] = rule
    data["schemas"]["CartItem"]["facets"] = {
        "storage": {
            "name": "cart_items",
            "indexes": [
                {
                    "fields": ["quantity"],
                    "unique": True,
                    "where": {"$ref": "#/expressions/core.Rule"},
                }
            ],
        }
    }
    return DryvIR.model_validate(data)


def test_storage_index_predicate_must_read_existing_schema_fields() -> None:
    rule = {**_POSITIVE, "left": _value("missing")}
    ir = _with_storage_index_predicate(_ir(rule=_POSITIVE), rule)
    assert "ir.schema.storage_index_unresolved_field" in _codes(ir)


def test_storage_index_predicate_must_resolve_to_boolean() -> None:
    ir = _with_storage_index_predicate(_ir(rule=_POSITIVE), _value("quantity"))
    assert "ir.schema.storage_index_type_mismatch" in _codes(ir)
