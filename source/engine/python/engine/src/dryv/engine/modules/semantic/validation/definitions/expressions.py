from __future__ import annotations

from typing import assert_never

from dryv.engine.contracts.semantic import DryvIR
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
from dryv.engine.contracts.semantic.foundation.naming import split_qualified_name
from dryv.engine.contracts.semantic.foundation.refs import ExpressionRef
from dryv.engine.modules.semantic.validation.common import _validate_group_reference
from dryv.engine.modules.semantic.validation.common.expressions import infer_expression
from dryv.engine.modules.semantic.validation.common.refs import _child, _error, _registry_name
from dryv.engine.modules.semantic.validation.common.temporal_support import _timezone
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def _dependencies(expression: ExpressionValue) -> set[str]:
    node = expression.root
    if isinstance(node, ExpressionRef):
        name = _registry_name(node.ref, "expressions")
        return set() if name is None else {name}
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
        return set()
    if isinstance(node, ComparisonExpression):
        return _dependencies(node.left) | _dependencies(node.right)
    if isinstance(node, (ArithmeticExpression, LogicalExpression)):
        result: set[str] = set()
        for item in node.values:
            result |= _dependencies(item)
        return result
    if isinstance(node, TextExpression):
        return _dependencies(node.value) | _dependencies(node.operand)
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
        return _dependencies(node.value)
    assert_never(node)


def _has_cycle(ir: DryvIR, start: str) -> bool:
    def visit(name: str, active: frozenset[str]) -> bool:
        if name in active:
            return True
        expression = ir.expressions.get(name)
        if expression is None:
            return False
        return any(visit(dep, active | {name}) for dep in _dependencies(expression.value))

    return visit(start, frozenset())


def _validate_node(ir: DryvIR, expression: ExpressionValue, path: str) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    node = expression.root
    if isinstance(node, ExpressionRef):
        name = _registry_name(node.ref, "expressions")
        if name is None or name not in ir.expressions:
            diagnostics.append(
                _error(
                    "ir.expression.unresolved_reference",
                    f"expression reference {node.ref!r} does not resolve",
                    path,
                )
            )
        return diagnostics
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
        return diagnostics
    if isinstance(node, ComparisonExpression):
        diagnostics.extend(_validate_node(ir, node.left, _child(path, "left")))
        diagnostics.extend(_validate_node(ir, node.right, _child(path, "right")))
        left = infer_expression(ir, node.left)
        right = infer_expression(ir, node.right)
        if (
            left.kind != "unknown"
            and right.kind != "unknown"
            and infer_expression(ir, expression).kind != "boolean"
        ):
            diagnostics.append(
                _error(
                    "ir.expression.operand_type_mismatch",
                    f"{node.operator} operands are not compatible",
                    path,
                )
            )
        return diagnostics
    if isinstance(node, (ArithmeticExpression, LogicalExpression)):
        for index, value in enumerate(node.values):
            diagnostics.extend(_validate_node(ir, value, _child(path, "values", str(index))))
        results = [infer_expression(ir, value) for value in node.values]
        known = [item for item in results if item.kind != "unknown"]
        if isinstance(node, LogicalExpression) and any(item.kind != "boolean" for item in known):
            diagnostics.append(
                _error(
                    "ir.expression.operand_type_mismatch",
                    f"{node.operator} requires boolean values",
                    _child(path, "values"),
                )
            )
        if isinstance(node, ArithmeticExpression) and known:
            result = infer_expression(ir, expression)
            if result.kind == "unknown" and len(known) == len(results):
                diagnostics.append(
                    _error(
                        "ir.expression.operand_type_mismatch",
                        f"{node.operator} values are not compatible",
                        _child(path, "values"),
                    )
                )
        return diagnostics
    if isinstance(node, UnaryExpression):
        diagnostics.extend(_validate_node(ir, node.value, _child(path, "value")))
        result = infer_expression(ir, node.value)
        if result.kind not in {"boolean", "unknown"}:
            diagnostics.append(
                _error(
                    "ir.expression.operand_type_mismatch",
                    "not requires a boolean value",
                    _child(path, "value"),
                )
            )
        return diagnostics
    if isinstance(node, (NullExpression, ExistsExpression)):
        diagnostics.extend(_validate_node(ir, node.value, _child(path, "value")))
        return diagnostics
    if isinstance(node, EmptyExpression):
        diagnostics.extend(_validate_node(ir, node.value, _child(path, "value")))
        source = infer_expression(ir, node.value)
        if source.kind in {"number", "boolean", "temporal", "duration"}:
            diagnostics.append(
                _error(
                    "ir.expression.operand_type_mismatch",
                    "is-empty requires a text or a collection",
                    _child(path, "value"),
                )
            )
        return diagnostics
    if isinstance(node, TextExpression):
        diagnostics.extend(_validate_node(ir, node.value, _child(path, "value")))
        diagnostics.extend(_validate_node(ir, node.operand, _child(path, "operand")))
        for field, operand in (("value", node.value), ("operand", node.operand)):
            result = infer_expression(ir, operand)
            if result.kind not in {"string", "unknown"}:
                diagnostics.append(
                    _error(
                        "ir.expression.operand_type_mismatch",
                        f"{node.function} requires text values",
                        _child(path, field),
                    )
                )
        return diagnostics
    if isinstance(node, InTimeZoneExpression):
        diagnostics.extend(_validate_node(ir, node.value, _child(path, "value")))
        try:
            _timezone(node.time_zone)
        except ValueError as exc:
            diagnostics.append(
                _error("ir.expression.invalid_time_zone", str(exc), _child(path, "time_zone"))
            )
        source = infer_expression(ir, node.value)
        if source.kind != "unknown" and not (
            source.kind == "temporal" and source.temporal_kind in {"instant", "zoned-date-time"}
        ):
            diagnostics.append(
                _error(
                    "ir.expression.operand_type_mismatch",
                    "in-time-zone requires an instant or zoned-date-time value",
                    _child(path, "value"),
                )
            )
        return diagnostics
    if isinstance(
        node,
        (
            DateExpression,
            TimeExpression,
            DateTimeExpression,
            InstantExpression,
            YearMonthExpression,
        ),
    ):
        diagnostics.extend(_validate_node(ir, node.value, _child(path, "value")))
        source = infer_expression(ir, node.value)
        allowed = {"zoned-date-time"}
        if isinstance(node, InstantExpression):
            allowed = {"zoned-date-time", "instant"}
        if source.kind != "unknown" and not (
            source.kind == "temporal" and source.temporal_kind in allowed
        ):
            diagnostics.append(
                _error(
                    "ir.expression.operand_type_mismatch",
                    f"{node.function} cannot convert the supplied temporal value",
                    _child(path, "value"),
                )
            )
        return diagnostics
    assert_never(node)


def _validate_expressions(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for name, expression in ir.expressions.items():
        path = _child("#/expressions", name)
        try:
            group_name, _ = split_qualified_name(name)
        except ValueError as exc:
            diagnostics.append(_error("ir.expression.invalid_name", str(exc), path))
        else:
            if group_name not in ir.groups:
                diagnostics.append(
                    _error(
                        "ir.expression.group_unresolved",
                        f"expression group {group_name!r} is not declared",
                        path,
                    )
                )
            if _registry_name(expression.group.ref, "groups") != group_name:
                diagnostics.append(
                    _error(
                        "ir.expression.group_mismatch",
                        "expression qualified identity must agree with its group reference",
                        _child(path, "group"),
                    )
                )
        diagnostics.extend(_validate_group_reference(ir, expression.group, _child(path, "group")))
        diagnostics.extend(_validate_node(ir, expression.value, _child(path, "value")))
        if _has_cycle(ir, name):
            diagnostics.append(
                _error("ir.expression.cycle", "expression references contain a cycle", path)
            )
    return diagnostics
