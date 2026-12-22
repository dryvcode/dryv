from __future__ import annotations

from typing import assert_never

from dryv.engine.contracts.semantic import Dependency, DryvIR
from dryv.engine.contracts.semantic.definitions.expressions import (
    ArithmeticExpression,
    ComparisonExpression,
    ContextExpression,
    DateExpression,
    DateTimeExpression,
    DurationExpression,
    EmptyExpression,
    ExistsExpression,
    ExpressionValue,
    InstantExpression,
    InTimeZoneExpression,
    LiteralExpression,
    LogicalExpression,
    NowExpression,
    NullExpression,
    SpatialExpression,
    TextExpression,
    TimeExpression,
    UnaryExpression,
    YearMonthExpression,
)
from dryv.engine.contracts.semantic.foundation.refs import ExpressionRef


def _inspect_expression_value(
    expression: ExpressionValue,
    *,
    source: str,
    dependencies: list[Dependency],
) -> None:
    node = expression.root
    if isinstance(node, ExpressionRef):
        dependencies.append(Dependency(source=source, target=node.ref, reason="source"))
        return
    if isinstance(
        node,
        (
            LiteralExpression,
            ContextExpression,
            DurationExpression,
            NowExpression,
            SpatialExpression,
        ),
    ):
        return
    if isinstance(node, ComparisonExpression):
        _inspect_expression_value(node.left, source=source, dependencies=dependencies)
        _inspect_expression_value(node.right, source=source, dependencies=dependencies)
        return
    if isinstance(node, (ArithmeticExpression, LogicalExpression)):
        for value in node.values:
            _inspect_expression_value(value, source=source, dependencies=dependencies)
        return
    if isinstance(node, TextExpression):
        _inspect_expression_value(node.value, source=source, dependencies=dependencies)
        _inspect_expression_value(node.operand, source=source, dependencies=dependencies)
        return
    if isinstance(
        node,
        (
            UnaryExpression,
            NullExpression,
            EmptyExpression,
            ExistsExpression,
            InTimeZoneExpression,
            DateExpression,
            TimeExpression,
            DateTimeExpression,
            InstantExpression,
            YearMonthExpression,
        ),
    ):
        _inspect_expression_value(node.value, source=source, dependencies=dependencies)
        return
    assert_never(node)


def _inspect_expressions(ir: DryvIR, dependencies: list[Dependency]) -> None:
    for name, expression in ir.expressions.items():
        _inspect_expression_value(
            expression.value,
            source=f"#/expressions/{name}",
            dependencies=dependencies,
        )
