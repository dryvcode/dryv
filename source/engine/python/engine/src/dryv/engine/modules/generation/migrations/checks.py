"""Lower canonical rules to typed CHECK nodes and bounded renderer tokens."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from dryv.engine.contracts.generation.context.migrations import (
    MigrationCheckContext,
    MigrationCheckLiteralContext,
    MigrationCheckTokenContext,
)
from dryv.engine.contracts.generation.context.persistence import RulePlan
from dryv.engine.contracts.generation.migrations.checks import (
    CheckLiteral,
    CheckNode,
    CheckOperator,
    CheckSnapshot,
)
from dryv.engine.contracts.semantic import DryvIR, ExpressionRef
from dryv.engine.contracts.semantic.foundation.common import CanonicalValue
from dryv.engine.modules.generation.persistence.rules import rule_plan
from dryv.engine.modules.semantic.storage_partitioning import PartitionColumn


def literal(value: CanonicalValue | None) -> CheckNode:
    scalar = None if value is None else value.root
    if scalar is None:
        result = CheckLiteral(kind="null")
    elif isinstance(scalar, bool):
        result = CheckLiteral(kind="boolean", text=str(scalar).lower())
    elif isinstance(scalar, (int, float)):
        result = CheckLiteral(kind="number", text=str(scalar))
    elif isinstance(scalar, str):
        result = CheckLiteral(kind="string", text=scalar)
    else:
        raise ValueError("database checks require scalar literals")
    return CheckNode(kind="literal", literal=result)


def normalize_rule(node: CheckNode, columns: Sequence[PartitionColumn] = ()) -> CheckNode:
    if node.kind == "literal" and node.literal is not None and node.literal.kind == "number":
        number = Decimal(node.literal.text)
        rendered = format(number, "f")
        text = (
            (rendered.rstrip("0").rstrip(".") if "." in rendered else rendered) if number else "0"
        )
        return CheckNode(kind="literal", literal=CheckLiteral(kind="number", text=text))
    if node.kind != "operation":
        return node
    children = [normalize_rule(child, columns) for child in node.children]
    operator = node.operator
    if operator in {"and", "or"}:
        children = [
            item
            for child in children
            for item in (
                child.children
                if child.kind == "operation" and child.operator == operator
                else [child]
            )
        ]
    if operator == "not":
        child = children[0]
        if child.kind == "operation" and child.operator in {"equal", "not-equal"}:
            return normalize_rule(
                CheckNode(
                    kind="operation",
                    operator="not-equal" if child.operator == "equal" else "equal",
                    children=child.children,
                )
            )
        if child.kind == "operation" and child.operator == "not":
            return child.children[0]
    if (
        operator in {"equal", "not-equal"}
        and children[0].literal is not None
        and children[0].literal.kind == "null"
    ):
        children.reverse()
    if operator in {
        "equal",
        "not-equal",
        "less-than",
        "less-than-or-equal",
        "greater-than",
        "greater-than-or-equal",
    }:
        for index, candidate in enumerate(children):
            other = children[1 - index]
            if (
                candidate.literal is None
                or candidate.literal.kind != "string"
                or other.kind != "field"
            ):
                continue
            column = next((column for column in columns if column.name == other.field), None)
            if column is None:
                continue
            text = candidate.literal.text
            if column.type == "uuid":
                text = str(UUID(text))
            elif column.type == "date":
                text = date.fromisoformat(text).isoformat()
            elif column.type in {"timestamp", "timestamptz"}:
                point = datetime.fromisoformat(text)
                if (point.tzinfo is not None) != (column.type == "timestamptz"):
                    raise ValueError("CHECK timestamp literal timezone does not match its column")
                text = (point.astimezone(UTC) if point.tzinfo is not None else point).isoformat(
                    sep=" "
                )
            children[index] = CheckNode(
                kind="literal", literal=CheckLiteral(kind="string", text=text)
            )
    if operator in {"add", "subtract", "multiply", "divide"} and len(children) > 2:
        value = children[0]
        for child in children[1:]:
            value = CheckNode(kind="operation", operator=operator, children=[value, child])
        return value
    return CheckNode(kind="operation", operator=operator, children=children)


def _from_plan(node: RulePlan) -> CheckNode:
    if node.kind == "literal":
        return literal(node.value)
    if node.kind == "context" and node.context == "value" and len(node.path) == 1:
        return CheckNode(kind="field", field=node.path[0])
    # Closed boundary conversion: no custom SQL or operator strings pass through.
    operators: dict[str, CheckOperator] = {
        "equal": "equal",
        "not-equal": "not-equal",
        "less-than": "less-than",
        "less-than-or-equal": "less-than-or-equal",
        "greater-than": "greater-than",
        "greater-than-or-equal": "greater-than-or-equal",
        "add": "add",
        "subtract": "subtract",
        "multiply": "multiply",
        "divide": "divide",
        "and": "and",
        "or": "or",
        "not": "not",
    }
    operator = "not" if node.kind == "not" else node.operator
    if node.kind not in {"compare", "arithmetic", "logical", "not"} or operator not in operators:
        raise ValueError(
            "database checks support only local fields, scalar literals, comparisons, arithmetic and logical rules"
        )
    return CheckNode(
        kind="operation",
        operator=operators[operator],
        children=[_from_plan(child) for child in node.children],
    )


def check_rule(
    ir: DryvIR, rule: ExpressionRef, columns: Sequence[PartitionColumn] = ()
) -> CheckNode:
    return normalize_rule(_from_plan(rule_plan(ir, rule)), columns)


def check_context(check: CheckSnapshot) -> MigrationCheckContext:
    def tokens(node: CheckNode, predicate: bool = False) -> list[MigrationCheckTokenContext]:
        if node.kind == "field":
            field = MigrationCheckTokenContext(kind="field", field=node.field)
            return (
                [
                    MigrationCheckTokenContext(kind="predicate-open"),
                    field,
                    MigrationCheckTokenContext(kind="predicate-close"),
                ]
                if predicate
                else [field]
            )
        if node.kind == "literal":
            assert node.literal is not None
            return [
                MigrationCheckTokenContext(
                    kind="literal",
                    literal=MigrationCheckLiteralContext(
                        kind=node.literal.kind, text=node.literal.text
                    ),
                )
            ]
        assert node.operator is not None
        if node.operator == "character-count":
            return [
                MigrationCheckTokenContext(kind="character-count", field=node.children[0].field)
            ]
        if node.operator == "element-count":
            return [MigrationCheckTokenContext(kind="element-count", field=node.children[0].field)]
        if node.operator == "enum-array":
            return [
                MigrationCheckTokenContext(
                    kind="enum-array",
                    field=node.children[0].field,
                    members=[
                        item.literal.text for item in node.children[1:] if item.literal is not None
                    ],
                )
            ]
        guarded = node.operator in {
            "matches",
            "less-than",
            "less-than-or-equal",
            "greater-than",
            "greater-than-or-equal",
        }
        result = [MigrationCheckTokenContext(kind="predicate-open" if guarded else "group-open")]
        if node.operator == "not":
            result.append(MigrationCheckTokenContext(kind="operator", operator="not"))
        for index, child in enumerate(node.children):
            if index:
                result.append(MigrationCheckTokenContext(kind="operator", operator=node.operator))
            result.extend(tokens(child, node.operator in {"and", "or", "not"}))
        result.append(
            MigrationCheckTokenContext(kind="predicate-close" if guarded else "group-close")
        )
        return result

    return MigrationCheckContext(name=check.name, tokens=tokens(check.rule, True))
