"""Condition trees (all, any, not) and the text and inequality operators in a read's filters."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.generation.context.persistence import PredicatePlan
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.queries import Query, leaf_conditions
from dryv.engine.modules.generation.persistence.planning import persistence_plan
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from .test_query_constants_and_keysets import _raw

_SCHEME = {"$ref": "#/schemas/catalog.Item"}


def _leaf(field: str, operator: str = "equal", **value: Any) -> dict[str, Any]:
    return {
        "kind": "comparison",
        "column": {"field": {**_SCHEME, "field": field}},
        "operator": operator,
        **value,
    }


def _with_where(where: list[dict[str, Any]]) -> dict[str, Any]:
    """The paged read with a text parameter `q` and the given filters."""
    raw = _raw()
    code = {"$ref": "#/properties/primitives/catalog.Code"}
    raw["queries"]["catalog.Items"]["where"] = where
    raw["queries"]["catalog.Items"]["parameters"]["q"] = {"value": code, "optional": True}
    operation = raw["operations"]["catalog.List"]
    operation["input"]["fields"].append({"name": "q", "value": code})
    operation["query"]["parameters"]["q"] = {
        "kind": "input",
        "port": {"$ref": "#/operations/catalog.List", "direction": "input", "field": "q"},
    }
    return raw


def _codes(raw: dict[str, Any]) -> list[str]:
    return [item.code for item in validate_runtime_ir(DryvIR.model_validate(raw)).diagnostics]


def test_conditions_nest_and_validate_their_leaves() -> None:
    raw = _with_where(
        [
            {
                "kind": "any",
                "items": [
                    {
                        "kind": "all",
                        "items": [
                            _leaf("state", constant="published"),
                            {"kind": "not", "item": _leaf("region", "not-equal", constant="eu")},
                        ],
                    },
                    _leaf("live", constant=True),
                ],
            }
        ]
    )
    assert _codes(raw) == []
    query = DryvIR.model_validate(raw).queries["catalog.Items"]
    assert isinstance(query, Query)
    assert [leaf.column.field.field for leaf in leaf_conditions(query.where)] == [
        "state",
        "region",
        "live",
    ]


def test_a_bad_leaf_inside_a_condition_is_reported() -> None:
    raw = _with_where([{"kind": "not", "item": _leaf("live", constant="yes")}])
    assert _codes(raw) != []


def test_empty_groups_are_refused() -> None:
    with pytest.raises(ValidationError):
        DryvIR.model_validate(_with_where([{"kind": "all", "items": []}]))


def test_text_operators_need_a_string_parameter_and_constants_only_equality() -> None:
    raw = _with_where([_leaf("code", "contains", parameter="q")])
    assert _codes(raw) == []
    raw = _with_where([_leaf("code", "ends-with", parameter="limit")])
    assert _codes(raw) != []
    with pytest.raises(ValidationError):
        DryvIR.model_validate(_with_where([_leaf("state", "contains", constant="x")]))
    assert _codes(_with_where([_leaf("state", "not-equal", constant="draft")])) == []


def test_the_plan_keeps_the_condition_tree() -> None:
    raw = _with_where(
        [{"kind": "any", "items": [_leaf("state", constant="a"), _leaf("live", constant=True)]}]
    )
    ir = DryvIR.model_validate(raw)
    plan = persistence_plan(ir, "catalog.List", ir.operations["catalog.List"])
    assert plan.read is not None
    root = plan.read.where[0]
    assert isinstance(root, PredicatePlan)
    assert root.operator == "any" and root.column is None
    assert [leaf.operator for leaf in root.leaves()] == ["equal", "equal"]
