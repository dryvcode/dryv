from __future__ import annotations

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic import DryvIR, NumberProperty
from dryv.engine.modules.semantic.schemas import effective_storage_namespace
from tests.support.ownership import TEST_GROUP


def test_money_in_major_units_is_decimal() -> None:
    money = NumberProperty(
        group=TEST_GROUP, kind="decimal", format="money", precision=12, scale=2, currency="KES"
    )
    assert money.currency == "KES"
    assert money.minor_units is None


def test_money_in_minor_units_is_integer() -> None:
    cents = NumberProperty(group=TEST_GROUP, kind="integer", format="money", minor_units=True)
    assert cents.minor_units is True

    with pytest.raises(ValidationError, match="minor units must be an integer"):
        NumberProperty(
            group=TEST_GROUP,
            kind="decimal",
            format="money",
            precision=12,
            scale=2,
            minor_units=True,
        )
    with pytest.raises(ValidationError, match="major units must be a decimal"):
        NumberProperty(group=TEST_GROUP, kind="integer", format="money")


def test_currency_only_applies_to_money() -> None:
    with pytest.raises(ValidationError, match="only valid for money"):
        NumberProperty(group=TEST_GROUP, kind="integer", currency="USD")
    with pytest.raises(ValidationError):
        NumberProperty(
            group=TEST_GROUP,
            kind="decimal",
            format="money",
            precision=12,
            scale=2,
            currency="usd",
        )


def _ir() -> DryvIR:
    group = {"$ref": "#/groups/commerce"}
    return DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "demo",
            "info": {"title": "Demo", "version": "1"},
            "groups": {
                "commerce": {"facets": {"storage": {"namespace": "commerce"}}},
                "carts": {"parent": group},
                "loose": {},
            },
            "schemas": {
                "Cart": {
                    "group": {"$ref": "#/groups/carts"},
                    "facets": {"storage": {"name": "carts"}},
                },
                "Ledger": {
                    "group": {"$ref": "#/groups/carts"},
                    "facets": {"storage": {"name": "ledger", "namespace": "finance"}},
                },
                "Note": {
                    "group": {"$ref": "#/groups/loose"},
                    "facets": {"storage": {"name": "notes"}},
                },
            },
        }
    )


def test_namespace_comes_from_schema_then_group_chain() -> None:
    ir = _ir()
    assert effective_storage_namespace(ir, "Cart") == "commerce"
    assert effective_storage_namespace(ir, "Ledger") == "finance"
    assert effective_storage_namespace(ir, "Note") is None
