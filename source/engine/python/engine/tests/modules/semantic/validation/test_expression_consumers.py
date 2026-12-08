from __future__ import annotations

from dryv.engine.contracts.semantic import (
    CompositeField,
    CompositeProperty,
    DryvIR,
    Expression,
    ExpressionRef,
    ExpressionValue,
    Group,
    GroupRef,
    Info,
    NumberProperty,
    Properties,
    Schema,
    SchemaField,
    StringProperty,
    TemporalProperty,
    TemporalRange,
    TemporalValue,
)
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from tests.support.ownership import TEST_GROUP, owner_groups


def _ref(name: str) -> ExpressionRef:
    return ExpressionRef(ref=f"#/expressions/{name}")


def _expr(value: object) -> ExpressionValue:
    return ExpressionValue.model_validate(value)


def test_composite_invariant_uses_implicit_current_value_context() -> None:
    ir = DryvIR(
        version="dryv.ir/v1alpha1",
        key="invariant",
        info=Info(title="Invariant", version="1"),
        groups={**owner_groups(), "shared": Group()},
        properties=Properties(
            primitives={"shared.Number": NumberProperty(group=TEST_GROUP, kind="number")},
            composites={
                "shared.Range": CompositeProperty(
                    group=TEST_GROUP,
                    fields={
                        "min": CompositeField(
                            kind="property", ref="#/properties/primitives/shared.Number"
                        ),
                        "max": CompositeField(
                            kind="property", ref="#/properties/primitives/shared.Number"
                        ),
                    },
                    invariants=[_ref("shared.ValidRange")],
                )
            },
        ),
        expressions={
            "shared.ValidRange": Expression(
                group=GroupRef(ref="#/groups/shared"),
                value=_expr(
                    {
                        "operator": "less-than-or-equal",
                        "left": {"context": "value", "path": ["min"]},
                        "right": {"context": "value", "path": ["max"]},
                    }
                ),
            )
        },
    )
    assert validate_runtime_ir(ir).valid


def test_computed_default_is_checked_against_target_type() -> None:
    ir = DryvIR(
        version="dryv.ir/v1alpha1",
        key="defaults",
        info=Info(title="Defaults", version="1"),
        groups={**owner_groups(), "users": Group()},
        properties=Properties(
            primitives={
                "users.Text": StringProperty(group=TEST_GROUP, kind="text"),
                "users.Number": NumberProperty(group=TEST_GROUP, kind="number"),
            }
        ),
        schemas={
            "users.Target": Schema(
                group=TEST_GROUP,
                fields={
                    "name": SchemaField(
                        kind="property",
                        ref="#/properties/primitives/users.Text",
                        default=_ref("users.DefaultName"),
                    )
                },
            ),
        },
        expressions={
            "users.DefaultName": Expression(
                group=GroupRef(ref="#/groups/users"), value=_expr({"value": "anonymous"})
            )
        },
    )
    assert validate_runtime_ir(ir).valid

    invalid = ir.model_copy(
        update={
            "schemas": {
                "users.Target": Schema(
                    group=TEST_GROUP,
                    fields={
                        "count": SchemaField(
                            kind="property",
                            ref="#/properties/primitives/users.Number",
                            default=_ref("users.DefaultName"),
                        )
                    },
                ),
            }
        }
    )
    assert any(
        item.code == "ir.default.type_mismatch" for item in validate_runtime_ir(invalid).diagnostics
    )


def test_temporal_bound_requires_explicit_compatible_conversion() -> None:
    current_date = _expr(
        {
            "function": "date",
            "value": {
                "function": "in-time-zone",
                "value": {"$ref": "#/expressions/shared.CurrentTime"},
                "time_zone": "Africa/Nairobi",
            },
        }
    )
    ir = DryvIR(
        version="dryv.ir/v1alpha1",
        key="temporal",
        info=Info(title="Temporal", version="1"),
        groups={**owner_groups(), "shared": Group()},
        expressions={
            "shared.CurrentTime": Expression(
                group=GroupRef(ref="#/groups/shared"), value=_expr({"function": "now"})
            ),
            "shared.CurrentDate": Expression(
                group=GroupRef(ref="#/groups/shared"), value=current_date
            ),
        },
        properties=Properties(
            temporal={
                "shared.Today": TemporalProperty(
                    group=TEST_GROUP,
                    kind="date",
                    range=TemporalRange(
                        max=TemporalValue.model_validate(
                            {"$ref": "#/expressions/shared.CurrentDate"}
                        )
                    ),
                )
            }
        ),
    )
    assert validate_runtime_ir(ir).valid

    invalid = ir.model_copy(
        update={
            "properties": Properties(
                temporal={
                    "shared.Today": TemporalProperty(
                        group=TEST_GROUP,
                        kind="date",
                        range=TemporalRange(
                            max=TemporalValue.model_validate(
                                {"$ref": "#/expressions/shared.CurrentTime"}
                            )
                        ),
                    )
                }
            )
        }
    )
    assert any(
        item.code == "ir.temporal.invalid_range"
        for item in validate_runtime_ir(invalid).diagnostics
    )
