"""Cached reads must not let one caller reuse the authority of another."""

from typing import Any

import pytest

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.persistence.planning import persistence_plan
from dryv.engine.modules.semantic.cache import invalidated_reads

from .test_query_constants_and_keysets import _G, _codes, _raw


def _cached(*, shared: bool = False) -> dict[str, Any]:
    raw = _raw()
    raw["operations"]["catalog.List"]["execution"] = {
        "cache": {"ttl": {"seconds": 30}, **({"shared": True} if shared else {})}
    }
    return raw


@pytest.mark.parametrize("shared", [True, False])
def test_only_explicit_public_opt_in_shares_results(shared: bool) -> None:
    raw = _cached(shared=shared)
    assert not _codes(raw)
    ir = DryvIR.model_validate(raw)
    plan = persistence_plan(ir, "catalog.List", ir.operations["catalog.List"])
    assert plan.cache_seconds == 30 and plan.cache_shared is shared


@pytest.mark.parametrize("boundary", ["caller", "policy", "sensitive"])
def test_private_inputs_cannot_be_shared(boundary: str) -> None:
    raw = _cached(shared=True)
    op = raw["operations"]["catalog.List"]
    if boundary == "caller":
        op["access"] = {"authenticated": True}
    elif boundary == "policy":
        raw["policies"] = {"catalog.Member": {"group": _G, "custom": True}}
        op["access"] = {"policies": [{"$ref": "#/policies/catalog.Member"}]}
    else:
        op["input"]["fields"][0]["sensitive"] = True
    assert "ir.cache.sharing_forbidden" in _codes(raw)
    del op["execution"]["cache"]["shared"]
    assert "ir.cache.sharing_forbidden" not in _codes(raw)


def test_invalidation_matches_store_and_explicit_references() -> None:
    raw = _cached()
    raw["stores"] = {"main": {}, "other": {}}
    raw["schemas"]["catalog.Item"]["facets"]["storage"]["store"] = {"$ref": "#/stores/main"}
    raw["operations"]["catalog.Write"] = {
        "group": _G,
        "effects": {"writes": [{"$ref": "#/stores/main"}]},
    }
    ir = DryvIR.model_validate(raw)
    assert invalidated_reads(ir, ir.operations["catalog.Write"]) == ["#/operations/catalog.List"]
    write = raw["operations"]["catalog.Write"]
    write["effects"]["writes"][0]["$ref"] = "#/stores/other"
    ir = DryvIR.model_validate(raw)
    assert not invalidated_reads(ir, ir.operations["catalog.Write"])
    write["execution"] = {"invalidates": [{"$ref": "#/operations/catalog.List"}]}
    ir = DryvIR.model_validate(raw)
    assert invalidated_reads(ir, ir.operations["catalog.Write"]) == ["#/operations/catalog.List"]
    write["execution"]["invalidates"] *= 2
    assert "ir.cache.invalidation_invalid" in _codes(raw)
    write["execution"] = raw["operations"]["catalog.List"]["execution"]
    assert "ir.cache.read_required" in _codes(raw)


def test_sharing_requires_a_boolean_and_refuses_nested_sensitive_values() -> None:
    from pydantic import ValidationError

    from .test_query_search import _search

    raw = _search()
    op = raw["operations"]["catalog.List"]
    op["execution"] = {"cache": {"ttl": {"seconds": 10}, "shared": "yes"}}
    with pytest.raises(ValidationError):
        DryvIR.model_validate(raw)
    op["execution"]["cache"]["shared"] = True
    assert not _codes(raw)
    raw["schemas"]["catalog.Bucket"]["fields"]["value"]["sensitive"] = True
    assert "ir.cache.sharing_forbidden" in _codes(raw)
