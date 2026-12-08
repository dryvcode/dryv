"""A property with no authored example gets a witness synthesised from its format and constraints."""

from __future__ import annotations

import re
from typing import Any

import pytest

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.examples import derive_example, derive_example_with_sources

_G = {"$ref": "#/groups/g"}


def _ir(
    prop: dict[str, Any], *, temporal: bool = False, examples: list[Any] | None = None
) -> DryvIR:
    definition = {"group": _G, **prop}
    if examples is not None:
        definition["examples"] = examples
    registry = (
        {"temporal": {"g.P": definition}} if temporal else {"primitives": {"g.P": definition}}
    )
    section = "temporal" if temporal else "primitives"
    return DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "synth",
            "info": {"title": "Synth", "version": "1"},
            "groups": {"g": {}},
            "properties": registry,
            "schemas": {
                "g.S": {
                    "group": _G,
                    "fields": {"p": {"kind": "property", "$ref": f"#/properties/{section}/g.P"}},
                }
            },
        }
    )


def _value(prop: dict[str, Any], **kwargs: Any) -> Any:
    example = derive_example(_ir(prop, **kwargs), "g.S")
    return None if example is None else example["p"]


@pytest.mark.parametrize(
    ("fmt", "check"),
    [
        ("uuid", r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"),
        ("ulid", r"^[0-9A-HJKMNP-TV-Z]{26}$"),
        ("email", r"^[^@\s]+@[^@\s]+\.[a-z]+$"),
        ("url", r"^https://"),
        ("ipv4", r"^\d+\.\d+\.\d+\.\d+$"),
        ("country-code", r"^[A-Z]{2}$"),
        ("currency-code", r"^[A-Z]{3}$"),
        ("semver", r"^\d+\.\d+\.\d+$"),
    ],
)
def test_string_formats_get_a_witness(fmt: str, check: str) -> None:
    value = _value({"type": "string", "kind": "format", "format": fmt})
    assert isinstance(value, str) and re.search(check, value), value


def test_text_respects_length_bounds() -> None:
    value = _value({"type": "string", "kind": "text", "length": {"min": 12, "max": 14}})
    assert isinstance(value, str) and 12 <= len(value) <= 14
    exact = _value({"type": "string", "kind": "text", "length": {"exact": 3}})
    assert isinstance(exact, str) and len(exact) == 3
    short = _value({"type": "string", "kind": "text", "length": {"max": 4}})
    assert isinstance(short, str) and 1 <= len(short) <= 4


def test_pattern_gets_a_matching_witness_within_length() -> None:
    for pattern, extra in [
        ("^[a-z0-9][a-z0-9-]*$", {"min": 3, "max": 20}),
        ("^[^A-Z]+$", {"max": 320}),
        ("^(code|tasks)$", {}),
    ]:
        prop: dict[str, Any] = {"type": "string", "kind": "text", "pattern": {"match": [pattern]}}
        if extra:
            prop["length"] = extra
        value = _value(prop)
        assert isinstance(value, str) and re.search(pattern, value), (pattern, value)
        if extra:
            assert extra.get("min", 0) <= len(value) <= extra["max"]


def test_unsatisfiable_or_unreadable_constraints_leave_the_value_unset() -> None:
    # Longer than any email witness allowed: no guessing.
    assert (
        _value({"type": "string", "kind": "format", "format": "email", "length": {"max": 3}})
        is None
    )
    # Lookahead has no simple witness.
    assert (
        _value({"type": "string", "kind": "text", "pattern": {"match": ["^(?=.*x)(?=.*y).+$"]}})
        is None
    )
    # Opposite bounds cannot be met by a multiple.
    assert (
        _value(
            {"type": "number", "kind": "integer", "range": {"min": 1, "max": 4}, "multiple_of": 5}
        )
        is None
    )


def test_numbers_respect_bounds_and_multiples() -> None:
    assert _value({"type": "number", "kind": "integer", "range": {"min": 10, "max": 20}}) == 10
    assert _value({"type": "number", "kind": "integer", "range": {"max": -5}}) == -5
    assert (
        _value({"type": "number", "kind": "integer", "range": {"min": 7}, "multiple_of": 5}) == 10
    )
    assert _value({"type": "number", "kind": "integer"}) == 1
    value = _value({"type": "number", "kind": "float", "range": {"min": 0.5, "max": 2.5}})
    assert isinstance(value, float) and 0.5 <= value <= 2.5
    assert (
        _value(
            {
                "type": "number",
                "kind": "integer",
                "bits": 8,
                "unsigned": True,
                "range": {"min": 0, "max": 255},
            }
        )
        == 0
    )


def test_boolean_and_enum() -> None:
    assert _value({"type": "boolean"}) is True


def test_temporal_kinds_are_iso_8601() -> None:
    instant = _value({"kind": "instant", "precision": "second"}, temporal=True)
    assert isinstance(instant, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", instant)
    millis = _value({"kind": "instant", "precision": "millisecond"}, temporal=True)
    assert isinstance(millis, str) and re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", millis
    )
    assert re.fullmatch(r"\d{4}-\d\d-\d\d", _value({"kind": "date"}, temporal=True))


def test_temporal_with_an_absolute_range_uses_its_bound_and_relative_rules_stay_unset() -> None:
    ranged = _value(
        {"kind": "date", "range": {"min": "2030-05-01", "max": "2030-12-31"}}, temporal=True
    )
    assert ranged == "2030-05-01"
    assert _value({"kind": "date", "past": True}, temporal=True) is None


def test_authored_examples_always_win() -> None:
    assert (
        _value({"type": "string", "kind": "format", "format": "uuid"}, examples=["authored-value"])
        == "authored-value"
    )
    ir = _ir({"type": "string", "kind": "format", "format": "uuid"}, examples=["authored-value"])
    derived = derive_example_with_sources(ir, "g.S")
    assert derived is not None
    assert [(s.field, s.origin) for s in derived.sources] == [("p", "authored-property")]


def test_each_value_says_where_it_came_from_and_is_deterministic() -> None:
    ir = _ir({"type": "string", "kind": "format", "format": "email"})
    first = derive_example_with_sources(ir, "g.S")
    second = derive_example_with_sources(ir, "g.S")
    assert first == second and first is not None
    (source,) = first.sources
    assert (source.field, source.origin, source.rule) == ("p", "synthesised", "format:email")


def test_enum_uses_its_first_value_and_says_so() -> None:
    raw = _ir({"type": "boolean"}).model_dump(mode="json", by_alias=True, exclude_none=True)
    raw["properties"]["enums"] = {
        "g.E": {"group": _G, "values": {"open": {"value": "open"}, "closed": {"value": "closed"}}}
    }
    raw["schemas"]["g.S"]["fields"]["p"] = {"kind": "property", "$ref": "#/properties/enums/g.E"}
    derived = derive_example_with_sources(DryvIR.model_validate(raw), "g.S")
    assert derived is not None and derived.value == {"p": "open"}
    assert derived.sources[0].origin == "enum-value"


def _ordered(kind: dict[str, Any], section: str, operator: str) -> DryvIR:
    raw = _ir({"type": "boolean"}).model_dump(mode="json", by_alias=True, exclude_none=True)
    raw["properties"] = {section: {"g.P": {"group": _G, **kind}}}
    ref = {"kind": "property", "$ref": f"#/properties/{section}/g.P"}
    raw["schemas"]["g.S"] = {
        "group": _G,
        "fields": {"start": ref, "end": ref},
        "invariants": [{"name": "Ordered", "rule": {"$ref": "#/expressions/g.Ordered"}}],
    }
    raw["expressions"] = {
        "g.Ordered": {
            "group": _G,
            "value": {
                "operator": operator,
                "left": {"context": "value", "path": ["end"]},
                "right": {"context": "value", "path": ["start"]},
            },
        }
    }
    return DryvIR.model_validate(raw)


def test_a_strict_order_between_two_synthesised_values_is_made_to_hold() -> None:
    later = derive_example(
        _ordered({"kind": "instant", "precision": "second"}, "temporal", "greater-than"), "g.S"
    )
    assert later is not None and later["end"] > later["start"]
    larger = derive_example(
        _ordered({"type": "number", "kind": "integer"}, "primitives", "greater-than"), "g.S"
    )
    assert larger == {"start": 1, "end": 2}
    earlier = derive_example(_ordered({"kind": "date"}, "temporal", "less-than"), "g.S")
    assert earlier is not None and earlier["end"] < earlier["start"]


def test_a_shift_never_leaves_the_property_bounds() -> None:
    ir = _ordered(
        {"type": "number", "kind": "integer", "range": {"min": 1, "max": 1}},
        "primitives",
        "greater-than",
    )
    assert derive_example(ir, "g.S") is None
