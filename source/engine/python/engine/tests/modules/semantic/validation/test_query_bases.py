"""Read bases: shared parameters and filters in one abstract parent over the same root."""

from __future__ import annotations

from typing import Any

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.queries import Query
from dryv.engine.modules.semantic.base_resolution import resolve_bases
from dryv.engine.modules.semantic.query_bases import query_lineage, reads
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from .test_queries import _ir

_QUERIES = "#/queries/"


def _raw() -> dict[str, Any]:
    raw = _ir().model_dump(mode="json", by_alias=True, exclude_none=True)
    schemes = raw["queries"]["reference.Schemes"]
    base = {
        "group": schemes["group"],
        "root": schemes["root"],
        "abstract": True,
        "parameters": schemes["parameters"],
        "where": schemes["where"],
        "roles": ["cheap"],
    }
    raw["queries"]["reference.Prefixed"] = base
    schemes["extends"] = {"$ref": f"{_QUERIES}reference.Prefixed"}
    schemes["parameters"] = {}
    schemes["where"] = []
    schemes["roles"] = ["costly"]
    return raw


def _codes(raw: dict[str, Any]) -> list[str]:
    return [item.code for item in validate_runtime_ir(DryvIR.model_validate(raw)).diagnostics]


def test_a_child_gets_the_base_parameters_and_filters_and_its_own_cost() -> None:
    raw = _raw()
    assert _codes(raw) == []
    ir = DryvIR.model_validate(raw)
    effective = resolve_bases(ir)
    child = effective.queries["reference.Schemes"]
    assert "reference.Prefixed" not in effective.queries
    assert isinstance(child, Query)
    assert "prefix" in child.parameters and len(child.where) == 1
    assert child.roles == ["costly"] and child.extends is not None
    assert query_lineage(reads(ir), "reference.Schemes") == ["reference.Prefixed"]


def test_a_base_must_read_the_same_root_and_be_abstract() -> None:
    other = _raw()
    other["queries"]["reference.Prefixed"]["root"] = {"$ref": "#/schemas/reference.SchemeRow"}
    assert "ir.query.base_root" in _codes(other)
    concrete = _raw()
    del concrete["queries"]["reference.Prefixed"]["abstract"]
    concrete["queries"]["reference.Prefixed"]["select"] = concrete["queries"]["reference.Schemes"][
        "select"
    ]
    assert "ir.query.parent_concrete" in _codes(concrete)


def test_an_abstract_read_selects_nothing_is_never_bound_and_has_no_cycle() -> None:
    selecting = _raw()
    selecting["queries"]["reference.Prefixed"]["select"] = selecting["queries"][
        "reference.Schemes"
    ]["select"]
    try:
        DryvIR.model_validate(selecting)
    except ValueError as error:
        assert "selects nothing" in str(error)
    else:
        raise AssertionError("an abstract read must not select")
    bound = _raw()
    bound["operations"]["reference.List"]["query"]["query"] = {
        "$ref": f"{_QUERIES}reference.Prefixed"
    }
    assert "ir.query.base_used" in _codes(bound)
    cyclic = _raw()
    cyclic["queries"]["reference.Prefixed"]["extends"] = {"$ref": f"{_QUERIES}reference.Prefixed"}
    assert "ir.query.inheritance_cycle" in _codes(cyclic)
