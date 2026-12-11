from __future__ import annotations

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic import (
    ArithmeticExpression,
    ComparisonExpression,
    ContextExpression,
    DryvIR,
    Expression,
    ExpressionRef,
    ExpressionValue,
    Group,
    GroupRef,
    Info,
    LogicalExpression,
    UnaryExpression,
)


def test_ir_has_first_class_named_expression_registry() -> None:
    expression = ExpressionValue.model_validate({"function": "now"})
    ir = DryvIR(
        version="dryv.ir/v1alpha1",
        key="expressions",
        info=Info(title="Expressions", version="1"),
        groups={"shared": Group()},
        expressions={
            "shared.CurrentTime": Expression(
                group=GroupRef(ref="#/groups/shared"), value=expression
            )
        },
    )
    declared = ir.expressions["shared.CurrentTime"]
    assert declared.value == expression
    assert declared.group.ref == "#/groups/shared"
    assert declared.feature is None
    assert ExpressionRef(ref="#/expressions/shared.CurrentTime").ref.endswith("shared.CurrentTime")


def test_expression_shapes_use_closed_semantic_vocabulary() -> None:
    comparison = ExpressionValue.model_validate(
        {
            "operator": "less-than-or-equal",
            "left": {"value": 1},
            "right": {"value": 2},
        }
    )
    arithmetic = ExpressionValue.model_validate(
        {"operator": "subtract", "values": [{"value": 5}, {"value": 2}]}
    )
    logical = ExpressionValue.model_validate(
        {"operator": "and", "values": [{"value": True}, {"value": False}]}
    )
    unary = ExpressionValue.model_validate({"operator": "not", "value": {"value": False}})
    context = ExpressionValue.model_validate({"context": "subject", "path": ["id"]})

    assert isinstance(comparison.root, ComparisonExpression)
    assert isinstance(arithmetic.root, ArithmeticExpression)
    assert isinstance(logical.root, LogicalExpression)
    assert isinstance(unary.root, UnaryExpression)
    assert isinstance(context.root, ContextExpression)
    assert comparison.root.operator == "less-than-or-equal"
    assert arithmetic.root.operator == "subtract"
    assert logical.root.operator == "and"
    assert unary.root.operator == "not"
    assert context.root.context == "subject"

    with pytest.raises(ValidationError):
        ExpressionValue.model_validate(
            {"operator": "execute", "left": {"value": 1}, "right": {"value": 2}}
        )
    with pytest.raises(ValidationError):
        ExpressionValue.model_validate({"function": "run-code"})
