from __future__ import annotations

from typing import get_args

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic import (
    ArrayTypeExpression,
    CanonicalValue,
    DryvIR,
    FieldArray,
    Info,
    LengthConstraint,
    NumberProperty,
    PatternConstraint,
    Properties,
    RangeConstraint,
    ReferenceTypeExpression,
    Schema,
    SchemaField,
    StringFormat,
    StringProperty,
    TemporalProperty,
    TemporalPropertyRef,
    TemporalRange,
    TemporalValue,
    TypeExpression,
)
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from tests.support.ownership import TEST_GROUP, owner_groups


def _primitive_ir(name: str, prop: StringProperty | NumberProperty) -> DryvIR:
    return DryvIR(
        groups=owner_groups(),
        version="dryv.ir/v1alpha1",
        key="constraints",
        info=Info(title="Constraints", version="1"),
        properties=Properties(primitives={name: prop}),
    )


def _temporal_ir(prop: TemporalProperty) -> DryvIR:
    return DryvIR(
        groups=owner_groups(),
        version="dryv.ir/v1alpha1",
        key="temporal",
        info=Info(title="Temporal", version="1"),
        properties=Properties(temporal={"Value": prop}),
    )


def temporal(value: object) -> TemporalValue:
    return TemporalValue.model_validate(value)


def test_length_supports_exact_or_bounds_but_never_both() -> None:
    assert LengthConstraint(exact=36).exact == 36
    assert LengthConstraint(min=1, max=5).min == 1
    with pytest.raises(ValidationError, match="exact"):
        LengthConstraint(exact=36, max=40)
    with pytest.raises(ValidationError, match="must not exceed"):
        LengthConstraint(min=6, max=5)


def test_range_requires_at_least_one_valid_bound() -> None:
    assert RangeConstraint(min=-90, max=90).max == 90
    with pytest.raises(ValidationError, match="requires"):
        RangeConstraint()
    with pytest.raises(ValidationError, match="must not exceed"):
        RangeConstraint(min=10, max=5)


def test_pattern_lists_are_explicit_unique_and_deterministic() -> None:
    pattern = PatternConstraint(
        match=[r"^[a-z]+@[^@]+$"],
        starts=["member", "admin"],
        ends=["@outlook.com", "@gmail.com"],
        allow=[r"@outlook\.com$", r"@gmail\.com$"],
        deny=[r"^blocked@"],
    )
    assert pattern.starts == ["admin", "member"]
    assert pattern.ends == ["@gmail.com", "@outlook.com"]
    with pytest.raises(ValidationError, match="unique"):
        PatternConstraint(allow=["x", "x"])
    with pytest.raises(ValidationError, match="at least one"):
        PatternConstraint()


def test_string_examples_must_satisfy_length_and_all_pattern_categories() -> None:
    valid = StringProperty(
        group=TEST_GROUP,
        kind="text",
        length=LengthConstraint(min=5, max=40),
        pattern=PatternConstraint(
            match=[r"^[a-z]+@gmail\.com$"],
            starts=["hello", "member"],
            ends=["@gmail.com"],
            allow=[r"@gmail\.com$"],
            deny=[r"^blocked@"],
        ),
        examples=[CanonicalValue(root="hello@gmail.com")],
    )
    assert validate_runtime_ir(_primitive_ir("Value", valid)).valid is True


def test_string_deny_rejects_even_when_allow_matches() -> None:
    prop = StringProperty(
        group=TEST_GROUP,
        kind="text",
        pattern=PatternConstraint(
            allow=[r"@gmail\.com$"],
            deny=[r"^blocked@"],
        ),
        examples=[CanonicalValue(root="blocked@gmail.com")],
    )
    result = validate_runtime_ir(_primitive_ir("Value", prop))
    assert any(item.code == "ir.example.type_mismatch" for item in result.diagnostics)


def test_typed_primitive_shapes_reject_meaningless_constraints_at_construction() -> None:
    with pytest.raises(ValidationError):
        StringProperty.model_validate({"type": "string", "kind": "text", "range": {"min": 0}})
    with pytest.raises(ValidationError):
        NumberProperty.model_validate(
            {"type": "number", "kind": "number", "pattern": {"match": ["x"]}}
        )


def test_custom_string_shapes_use_text_with_a_pattern() -> None:
    prop = StringProperty(
        group=TEST_GROUP,
        kind="text",
        length=LengthConstraint(max=40),
        pattern=PatternConstraint(starts=["ACCT-"]),
        examples=[CanonicalValue(root="ACCT-123")],
    )
    result = validate_runtime_ir(_primitive_ir("AccountCode", prop))
    assert result.valid, result.diagnostics


def test_every_canonical_string_format_is_accepted() -> None:
    for value in get_args(StringFormat):
        StringProperty(group=TEST_GROUP, kind="format", format=value)


def test_known_number_helper_format_requires_canonical_shape() -> None:
    valid = NumberProperty(
        group=TEST_GROUP,
        kind="integer",
        format="int32",
        bits=32,
        unsigned=False,
    )
    assert validate_runtime_ir(_primitive_ir("Value", valid)).valid

    invalid = NumberProperty(
        group=TEST_GROUP, kind="integer", format="int32", bits=16, unsigned=False
    )
    result = validate_runtime_ir(_primitive_ir("Value", invalid))
    assert any(item.code == "ir.primitive.invalid_format_shape" for item in result.diagnostics)


def test_number_helper_format_requires_canonical_range() -> None:
    valid = NumberProperty(
        group=TEST_GROUP,
        kind="integer",
        format="port",
        range=RangeConstraint(min=0, max=65535),
    )
    invalid = NumberProperty(
        group=TEST_GROUP,
        kind="integer",
        format="port",
        range=RangeConstraint(min=1, max=65535),
    )

    assert validate_runtime_ir(_primitive_ir("Port", valid)).valid
    result = validate_runtime_ir(_primitive_ir("Port", invalid))
    assert any(item.code == "ir.primitive.invalid_format_constraint" for item in result.diagnostics)


def test_decimal_requires_precision_and_scale_and_enforces_examples() -> None:
    valid = NumberProperty(
        group=TEST_GROUP,
        kind="decimal",
        format="money",
        precision=6,
        scale=2,
        examples=[CanonicalValue(root=1234.56)],
    )
    invalid_example = NumberProperty(
        group=TEST_GROUP,
        kind="decimal",
        format="money",
        precision=6,
        scale=2,
        examples=[CanonicalValue(root=1234.567)],
    )
    assert validate_runtime_ir(_primitive_ir("Price", valid)).valid
    result = validate_runtime_ir(_primitive_ir("Price", invalid_example))
    assert any(item.code == "ir.example.type_mismatch" for item in result.diagnostics)


def test_multiple_of_and_numeric_range_are_preserved() -> None:
    prop = NumberProperty(
        group=TEST_GROUP,
        kind="decimal",
        precision=5,
        scale=2,
        multiple_of=0.25,
        range=RangeConstraint(min=0, max=100),
        examples=[CanonicalValue(root=25.5)],
    )
    assert validate_runtime_ir(_primitive_ir("Value", prop)).valid


def test_temporal_absolute_bounds_are_canonical_values() -> None:
    prop = TemporalProperty(
        group=TEST_GROUP,
        kind="date",
        range=TemporalRange(
            min=temporal("2020-01-01"),
            max=temporal("2030-12-31"),
        ),
    )
    dumped = prop.model_dump(mode="json", by_alias=True, exclude_none=True)
    assert dumped["range"] == {"min": "2020-01-01", "max": "2030-12-31"}


def test_temporal_date_examples_are_validated_against_range() -> None:
    prop = TemporalProperty(
        group=TEST_GROUP,
        kind="date",
        range=TemporalRange(
            min=temporal("2020-01-01"),
            max=temporal("2030-12-31"),
        ),
        examples=[CanonicalValue(root="2031-01-01")],
    )
    result = validate_runtime_ir(_temporal_ir(prop))
    assert any(item.code == "ir.example.type_mismatch" for item in result.diagnostics)


def test_temporal_authoring_component_shape_is_not_canonical_ir() -> None:
    with pytest.raises(ValidationError):
        TemporalValue.model_validate({"year": 2026, "month": 9, "day": 11})


def test_temporal_invalid_calendar_date_is_rejected() -> None:
    prop = TemporalProperty(
        group=TEST_GROUP,
        kind="date",
        range=TemporalRange(min=temporal("2026-02-29")),
    )
    result = validate_runtime_ir(_temporal_ir(prop))
    assert any(item.code == "ir.temporal.invalid_range" for item in result.diagnostics)


def test_temporal_time_requires_normalized_seconds() -> None:
    invalid = TemporalProperty(
        group=TEST_GROUP, kind="time", range=TemporalRange(min=temporal("09:30"))
    )
    valid = TemporalProperty(
        group=TEST_GROUP, kind="time", range=TemporalRange(min=temporal("09:30:00"))
    )
    assert any(
        item.code == "ir.temporal.invalid_range"
        for item in validate_runtime_ir(_temporal_ir(invalid)).diagnostics
    )
    assert validate_runtime_ir(_temporal_ir(valid)).valid is True


def test_date_time_is_local_and_instant_is_utc() -> None:
    local = TemporalProperty(
        group=TEST_GROUP,
        kind="date-time",
        range=TemporalRange(min=temporal("2026-09-11T12:00:00")),
    )
    instant = TemporalProperty(
        group=TEST_GROUP,
        kind="instant",
        precision="millisecond",
        range=TemporalRange(min=temporal("2026-09-11T09:00:00.000Z")),
    )
    wrong_local = TemporalProperty(
        group=TEST_GROUP,
        kind="date-time",
        range=TemporalRange(min=temporal("2026-09-11T09:00:00Z")),
    )

    assert validate_runtime_ir(_temporal_ir(local)).valid
    assert validate_runtime_ir(_temporal_ir(instant)).valid
    assert any(
        item.code == "ir.temporal.invalid_range"
        for item in validate_runtime_ir(_temporal_ir(wrong_local)).diagnostics
    )


def test_zoned_date_time_preserves_offset_timezone_and_precision() -> None:
    value = "2026-09-11T12:30:00.000+03:00[Africa/Nairobi]"
    prop = TemporalProperty(
        group=TEST_GROUP,
        kind="zoned-date-time",
        precision="millisecond",
        range=TemporalRange(min=temporal(value)),
        examples=[CanonicalValue(root=value)],
    )
    result = validate_runtime_ir(_temporal_ir(prop))
    assert result.valid is True, result.diagnostics


def test_zoned_date_time_rejects_offset_that_disagrees_with_timezone() -> None:
    prop = TemporalProperty(
        group=TEST_GROUP,
        kind="zoned-date-time",
        precision="second",
        range=TemporalRange(min=temporal("2026-09-11T12:30:00+02:00[Africa/Nairobi]")),
    )
    result = validate_runtime_ir(_temporal_ir(prop))
    assert any(item.code == "ir.temporal.invalid_range" for item in result.diagnostics)


def test_temporal_timezone_context_is_iana_and_serialized_in_snake_case() -> None:
    prop = TemporalProperty(group=TEST_GROUP, kind="date", past=True, time_zone="Africa/Nairobi")
    result = validate_runtime_ir(_temporal_ir(prop))
    assert result.valid is True, result.diagnostics
    dumped = prop.model_dump(mode="json", by_alias=True, exclude_none=True)
    assert dumped["time_zone"] == "Africa/Nairobi"

    invalid = TemporalProperty(
        group=TEST_GROUP, kind="date", past=True, time_zone="Mars/Olympus_Mons"
    )
    invalid_result = validate_runtime_ir(_temporal_ir(invalid))
    assert any(item.code == "ir.temporal.invalid_time_zone" for item in invalid_result.diagnostics)


def test_duration_range_uses_fixed_iso_duration_bounds() -> None:
    valid = TemporalProperty(
        group=TEST_GROUP,
        kind="duration",
        range=TemporalRange(min=temporal("PT1S"), max=temporal("PT2S")),
        examples=[CanonicalValue(root="PT1.5S")],
    )
    outside = TemporalProperty(
        group=TEST_GROUP,
        kind="duration",
        range=TemporalRange(min=temporal("PT1S"), max=temporal("PT2S")),
        examples=[CanonicalValue(root="PT3S")],
    )

    assert validate_runtime_ir(_temporal_ir(valid)).valid
    result = validate_runtime_ir(_temporal_ir(outside))
    assert any(item.code == "ir.example.type_mismatch" for item in result.diagnostics)


def test_duration_range_rejects_calendar_dependent_months_and_years() -> None:
    prop = TemporalProperty(
        group=TEST_GROUP,
        kind="duration",
        range=TemporalRange(min=temporal("P1M")),
    )
    result = validate_runtime_ir(_temporal_ir(prop))
    assert any(item.code == "ir.temporal.invalid_range" for item in result.diagnostics)


def test_interval_range_constrains_elapsed_duration() -> None:
    point = TemporalProperty(group=TEST_GROUP, kind="instant", precision="second")
    valid_interval = TemporalProperty(
        group=TEST_GROUP,
        kind="interval",
        point=TemporalPropertyRef(ref="#/properties/temporal/Point"),
        range=TemporalRange(min=temporal("PT1H"), max=temporal("PT2H")),
        examples=[
            CanonicalValue.model_validate(
                {"start": "2026-09-11T09:00:00Z", "end": "2026-09-11T10:30:00Z"}
            )
        ],
    )
    outside_interval = valid_interval.model_copy(
        update={
            "examples": [
                CanonicalValue.model_validate(
                    {"start": "2026-09-11T09:00:00Z", "end": "2026-09-11T12:00:00Z"}
                )
            ]
        }
    )

    valid_ir = DryvIR(
        groups=owner_groups(),
        version="dryv.ir/v1alpha1",
        key="interval",
        info=Info(title="Interval", version="1"),
        properties=Properties(temporal={"Point": point, "Window": valid_interval}),
    )
    outside_ir = valid_ir.model_copy(
        update={"properties": Properties(temporal={"Point": point, "Window": outside_interval})}
    )

    assert validate_runtime_ir(valid_ir).valid
    outside_result = validate_runtime_ir(outside_ir)
    assert any(item.code == "ir.example.type_mismatch" for item in outside_result.diagnostics)


def test_interval_point_must_be_an_actual_temporal_point() -> None:
    duration = TemporalProperty(group=TEST_GROUP, kind="duration")
    interval = TemporalProperty(
        group=TEST_GROUP,
        kind="interval",
        point=TemporalPropertyRef(ref="#/properties/temporal/Duration"),
    )
    ir = DryvIR(
        groups=owner_groups(),
        version="dryv.ir/v1alpha1",
        key="interval-point",
        info=Info(title="Interval Point", version="1"),
        properties=Properties(temporal={"Duration": duration, "Window": interval}),
    )
    result = validate_runtime_ir(ir)
    assert any(item.code == "ir.temporal.invalid_point" for item in result.diagnostics)


def test_array_type_expression_carries_length_constraint() -> None:
    expression = TypeExpression(
        root=ArrayTypeExpression(
            items=TypeExpression(root=ReferenceTypeExpression(ref="#/properties/primitives/Value")),
            length=LengthConstraint(min=1, max=5),
        )
    )
    dumped = expression.model_dump(mode="json", by_alias=True, exclude_none=True)
    assert dumped == {
        "kind": "array",
        "items": {
            "kind": "reference",
            "$ref": "#/properties/primitives/Value",
        },
        "length": {"min": 1, "max": 5},
    }


def test_schema_field_array_usage_enforces_default_length() -> None:
    ir = DryvIR(
        groups=owner_groups(),
        version="dryv.ir/v1alpha1",
        key="field-array",
        info=Info(title="Field Array", version="1"),
        properties=Properties(primitives={"Value": StringProperty(group=TEST_GROUP, kind="text")}),
        schemas={
            "Example": Schema(
                group=TEST_GROUP,
                fields={
                    "values": SchemaField(
                        kind="property",
                        ref="#/properties/primitives/Value",
                        array=FieldArray(min=2, max=2),
                        default=CanonicalValue.model_validate(["one"]),
                    )
                },
            )
        },
    )
    result = validate_runtime_ir(ir)
    assert any(item.code == "ir.default.type_mismatch" for item in result.diagnostics)


def test_nonportable_pattern_construct_is_rejected_by_runtime() -> None:
    prop = StringProperty(
        group=TEST_GROUP,
        kind="text",
        pattern=PatternConstraint(match=[r"^(?=admin)admin$"]),
    )
    result = validate_runtime_ir(_primitive_ir("Value", prop))
    assert any(item.code == "ir.primitive.invalid_pattern" for item in result.diagnostics)
