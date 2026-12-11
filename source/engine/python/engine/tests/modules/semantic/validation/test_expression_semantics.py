from __future__ import annotations

from datetime import UTC, datetime

from dryv.engine.contracts.semantic import (
    DryvIR,
    Expression,
    ExpressionRef,
    ExpressionValue,
    Feature,
    FeatureRef,
    Group,
    GroupRef,
    Info,
)
from dryv.engine.modules.semantic.validation import inspect_runtime_ir, validate_runtime_ir
from dryv.engine.modules.semantic.validation.common.expressions import (
    evaluate_expression,
    infer_expression,
)


def _ref(name: str) -> ExpressionRef:
    return ExpressionRef(ref=f"#/expressions/{name}")


def _expr(value: object) -> ExpressionValue:
    return ExpressionValue.model_validate(value)


def test_expression_identity_must_be_group_qualified_and_group_must_exist() -> None:
    bad_name = DryvIR(
        version="dryv.ir/v1alpha1",
        key="bad-name",
        info=Info(title="Bad", version="1"),
        groups={"shared": Group()},
        expressions={
            "CurrentTime": Expression(
                group=GroupRef(ref="#/groups/shared"), value=_expr({"function": "now"})
            )
        },
    )
    assert any(
        item.code == "ir.expression.invalid_name"
        for item in validate_runtime_ir(bad_name).diagnostics
    )

    missing_group = DryvIR(
        version="dryv.ir/v1alpha1",
        key="bad-group",
        info=Info(title="Bad", version="1"),
        expressions={
            "shared.CurrentTime": Expression(
                group=GroupRef(ref="#/groups/shared"), value=_expr({"function": "now"})
            )
        },
    )
    assert any(
        item.code == "ir.expression.group_unresolved"
        for item in validate_runtime_ir(missing_group).diagnostics
    )


def test_expression_refs_resolve_and_cycles_are_rejected() -> None:
    ir = DryvIR(
        version="dryv.ir/v1alpha1",
        key="cycles",
        info=Info(title="Cycles", version="1"),
        groups={"shared": Group()},
        expressions={
            "shared.A": Expression(
                group=GroupRef(ref="#/groups/shared"),
                value=_expr({"$ref": "#/expressions/shared.B"}),
            ),
            "shared.B": Expression(
                group=GroupRef(ref="#/groups/shared"),
                value=_expr({"$ref": "#/expressions/shared.A"}),
            ),
        },
    )
    result = validate_runtime_ir(ir)
    assert any(item.code == "ir.expression.cycle" for item in result.diagnostics)


def test_expression_references_are_visible_in_runtime_inspection() -> None:
    ir = DryvIR(
        version="dryv.ir/v1alpha1",
        key="inspection",
        info=Info(title="Inspection", version="1"),
        groups={"shared": Group()},
        expressions={
            "shared.CurrentTime": Expression(
                group=GroupRef(ref="#/groups/shared"), value=_expr({"function": "now"})
            ),
            "shared.Stable": Expression(
                group=GroupRef(ref="#/groups/shared"),
                value=_expr(
                    {
                        "operator": "equal",
                        "left": {"$ref": "#/expressions/shared.CurrentTime"},
                        "right": {"$ref": "#/expressions/shared.CurrentTime"},
                    }
                ),
            ),
        },
    )

    inspection = inspect_runtime_ir(ir)
    assert any(
        dependency.source == "#/expressions/shared.Stable"
        and dependency.target == "#/expressions/shared.CurrentTime"
        and dependency.reason == "source"
        for dependency in inspection.dependencies
    )


def test_result_inference_is_structural_and_now_is_always_instant() -> None:
    ir = DryvIR(
        version="dryv.ir/v1alpha1",
        key="results",
        info=Info(title="Results", version="1"),
        groups={"shared": Group()},
        expressions={
            "shared.CurrentTime": Expression(
                group=GroupRef(ref="#/groups/shared"), value=_expr({"function": "now"})
            ),
            "shared.IsEqual": Expression(
                group=GroupRef(ref="#/groups/shared"),
                value=_expr(
                    {
                        "operator": "equal",
                        "left": {"value": 1},
                        "right": {"value": 1},
                    }
                ),
            ),
        },
    )
    now_result = infer_expression(ir, _ref("shared.CurrentTime"))
    boolean_result = infer_expression(ir, _ref("shared.IsEqual"))
    assert now_result.kind == "temporal"
    assert now_result.temporal_kind == "instant"
    assert boolean_result.kind == "boolean"


def test_null_equality_is_a_boolean_null_check_for_untyped_operands() -> None:
    ir = DryvIR(
        version="dryv.ir/v1alpha1",
        key="null-checks",
        info=Info(title="Null checks", version="1"),
    )
    field = {"context": "value", "path": ["effective_until"]}
    null = {"value": None}

    for operator, left, right in (
        ("equal", field, null),
        ("equal", null, field),
        ("not-equal", field, null),
        ("not-equal", null, field),
    ):
        result = infer_expression(
            ir,
            _expr({"operator": operator, "left": left, "right": right}),
        )
        assert result.kind == "boolean"

    ordered_comparison = infer_expression(
        ir,
        _expr({"operator": "less-than", "left": field, "right": null}),
    )
    assert ordered_comparison.kind == "unknown"


def test_one_evaluation_run_uses_one_stable_now_timestamp() -> None:
    ir = DryvIR(
        version="dryv.ir/v1alpha1",
        key="clock",
        info=Info(title="Clock", version="1"),
        groups={"shared": Group()},
        expressions={
            "shared.CurrentTime": Expression(
                group=GroupRef(ref="#/groups/shared"), value=_expr({"function": "now"})
            ),
            "shared.Stable": Expression(
                group=GroupRef(ref="#/groups/shared"),
                value=_expr(
                    {
                        "operator": "equal",
                        "left": {"$ref": "#/expressions/shared.CurrentTime"},
                        "right": {"$ref": "#/expressions/shared.CurrentTime"},
                    }
                ),
            ),
        },
    )
    timestamp = datetime(2026, 9, 13, 12, 0, tzinfo=UTC)
    assert evaluate_expression(ir, _ref("shared.Stable"), now=timestamp) is True


def _owned_ir(expression: Expression) -> DryvIR:
    return DryvIR(
        version="dryv.ir/v1alpha1",
        key="owned-expressions",
        info=Info(title="Owned", version="1"),
        groups={"pricing": Group(), "shared": Group()},
        features={"pricing.Quotes": Feature(group=GroupRef(ref="#/groups/pricing"))},
        expressions={"pricing.IsExpensive": expression},
    )


def test_expression_is_an_owned_declaration_with_metadata() -> None:
    ir = _owned_ir(
        Expression(
            group=GroupRef(ref="#/groups/pricing"),
            feature=FeatureRef(ref="#/features/pricing.Quotes"),
            description="True when the quote exceeds the threshold",
            tags=["pricing"],
            value=_expr({"value": True}),
        )
    )
    assert validate_runtime_ir(ir).valid


def test_expression_group_must_match_its_qualified_name() -> None:
    ir = _owned_ir(Expression(group=GroupRef(ref="#/groups/shared"), value=_expr({"value": True})))
    codes = {item.code for item in validate_runtime_ir(ir).diagnostics}
    assert "ir.expression.group_mismatch" in codes


def test_expression_feature_must_share_its_group() -> None:
    ir = _owned_ir(
        Expression(
            group=GroupRef(ref="#/groups/pricing"),
            feature=FeatureRef(ref="#/features/pricing.Missing"),
            value=_expr({"value": True}),
        )
    )
    codes = {item.code for item in validate_runtime_ir(ir).diagnostics}
    assert "ir.feature.unresolved_reference" in codes
