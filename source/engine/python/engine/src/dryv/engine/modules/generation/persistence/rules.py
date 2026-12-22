from __future__ import annotations

from dryv.engine.contracts.generation.context.persistence import RulePlan
from dryv.engine.contracts.semantic import DryvIR, ExpressionRef
from dryv.engine.contracts.semantic.definitions.expressions import (
    ArithmeticExpression,
    ComparisonExpression,
    ContextExpression,
    EmptyExpression,
    ExistsExpression,
    ExpressionValue,
    LiteralExpression,
    LogicalExpression,
    NowExpression,
    NullExpression,
    TextExpression,
    UnaryExpression,
)


def rule_plan(
    ir: DryvIR, rule: ExpressionRef | ExpressionValue, seen: frozenset[str] = frozenset()
) -> RulePlan:
    node = rule.root if isinstance(rule, ExpressionValue) else rule
    if isinstance(node, ExpressionRef):
        if node.ref in seen:
            raise ValueError("recursive rule cannot be generated")
        definition = ir.expressions.get(node.ref.removeprefix("#/expressions/"))
        if definition is None:
            raise ValueError("rule does not resolve")
        return rule_plan(ir, definition.value, seen | {node.ref})
    if isinstance(node, LiteralExpression):
        return RulePlan(kind="literal", value=node.value)
    if isinstance(node, ContextExpression):
        return RulePlan(kind="context", context=node.context, path=node.path)
    if isinstance(node, ComparisonExpression):
        return RulePlan(
            kind="compare",
            operator=node.operator,
            children=[rule_plan(ir, node.left, seen), rule_plan(ir, node.right, seen)],
        )
    if isinstance(node, (ArithmeticExpression, LogicalExpression)):
        return RulePlan(
            kind="arithmetic" if isinstance(node, ArithmeticExpression) else "logical",
            operator=node.operator,
            children=[rule_plan(ir, item, seen) for item in node.values],
        )
    if isinstance(node, UnaryExpression):
        return RulePlan(kind="not", children=[rule_plan(ir, node.value, seen)])
    if isinstance(node, NowExpression):
        return RulePlan(kind="now")
    if isinstance(node, NullExpression):
        return RulePlan(kind="null", children=[rule_plan(ir, node.value, seen)])
    if isinstance(node, EmptyExpression):
        return RulePlan(kind="empty", children=[rule_plan(ir, node.value, seen)])
    if isinstance(node, TextExpression):
        return RulePlan(
            kind="text",
            operator=node.function,
            children=[rule_plan(ir, node.value, seen), rule_plan(ir, node.operand, seen)],
        )
    if isinstance(node, ExistsExpression):
        raise ValueError(
            "rule function exists names a related record and cannot be generated as a "
            "persistence check; use it in a policy or condition instead"
        )
    raise ValueError(f"rule node {type(node).__name__} is unsupported by persistence generation")
