from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, assert_never, cast

from dryv.engine.contracts.semantic import (
    ArrayTypeExpression,
    DryvIR,
    LiteralTypeExpression,
    NullableTypeExpression,
    PrimitiveTypeExpression,
    ReferenceTypeExpression,
    TypeExpression,
)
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
from dryv.engine.contracts.semantic.foundation.common import CanonicalValue
from dryv.engine.contracts.semantic.foundation.refs import ExpressionRef
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .refs import _error, _reference_kind, _registry_name
from .schema import _field_expression, _resolve_schema_field
from .temporal_support import _apply_duration, _timezone


@dataclass(frozen=True)
class ExpressionResult:
    kind: str
    temporal_kind: str | None = None
    type: TypeExpression | None = None


BOOLEAN_RESULT = ExpressionResult("boolean")
NUMBER_RESULT = ExpressionResult("number")
STRING_RESULT = ExpressionResult("string")
DURATION_RESULT = ExpressionResult("duration")
UNKNOWN_RESULT = ExpressionResult("unknown")


def _unwrap(value: object) -> object:
    return value.root if isinstance(value, CanonicalValue) else value


def _is_null_literal(node: object) -> bool:
    node = node.root if isinstance(node, ExpressionValue) else node
    return isinstance(node, LiteralExpression) and _unwrap(node.value) is None


def _literal_result(value: object) -> ExpressionResult:
    value = _unwrap(value)
    if isinstance(value, bool):
        return BOOLEAN_RESULT
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return NUMBER_RESULT
    if isinstance(value, str):
        return STRING_RESULT
    return UNKNOWN_RESULT


def _result_from_type(ir: DryvIR, expression: TypeExpression) -> ExpressionResult:
    current = expression.root
    if isinstance(current, NullableTypeExpression):
        return _result_from_type(ir, current.value)
    if isinstance(current, PrimitiveTypeExpression):
        return ExpressionResult(current.name, type=expression)
    if isinstance(current, LiteralTypeExpression):
        result = _literal_result(current.value)
        return ExpressionResult(result.kind, result.temporal_kind, expression)
    if isinstance(current, ReferenceTypeExpression):
        target = _reference_kind(current.ref)
        if target is None:
            return ExpressionResult("unknown", type=expression)
        kind, name = target
        if kind == "primitive":
            primitive_prop = ir.properties.primitives.get(name)
            if primitive_prop is None:
                return ExpressionResult("unknown", type=expression)
            return ExpressionResult(primitive_prop.type, type=expression)
        if kind == "temporal":
            temporal_prop = ir.properties.temporal.get(name)
            if temporal_prop is None:
                return ExpressionResult("unknown", type=expression)
            if temporal_prop.kind == "duration":
                return ExpressionResult("duration", type=expression)
            return ExpressionResult("temporal", temporal_kind=temporal_prop.kind, type=expression)
        if kind == "enum":
            enum_prop = ir.properties.enums.get(name)
            if enum_prop is None:
                return ExpressionResult("unknown", type=expression)
            member_kinds = {
                _literal_result(member.value).kind for member in enum_prop.values.values()
            }
            if len(member_kinds) == 1:
                return ExpressionResult(next(iter(member_kinds)), type=expression)
            return ExpressionResult("value", type=expression)
        return ExpressionResult(kind, type=expression)
    return ExpressionResult("value", type=expression)


def _context_path_type(
    ir: DryvIR,
    expression: TypeExpression,
    path: list[str],
) -> TypeExpression | None:
    current = expression
    for segment in path:
        root = current.root
        if isinstance(root, NullableTypeExpression):
            current = root.value
            root = current.root
        if isinstance(root, ArrayTypeExpression):
            return None
        if not isinstance(root, ReferenceTypeExpression):
            return None
        target = _reference_kind(root.ref)
        if target is None:
            return None
        kind, name = target
        if kind == "schema":
            schema_field = _resolve_schema_field(ir, f"#/schemas/{name}/fields/{segment}")
            if schema_field is None:
                return None
            current = _field_expression(schema_field[2])
            continue
        if kind == "composite":
            composite = ir.properties.composites.get(name)
            composite_field = None if composite is None else composite.fields.get(segment)
            if composite_field is None:
                return None
            current = _field_expression(composite_field)
            continue
        return None
    return current


def infer_expression(
    ir: DryvIR,
    expression: ExpressionValue | ExpressionRef,
    contexts: Mapping[str, TypeExpression] | None = None,
    seen: frozenset[str] = frozenset(),
) -> ExpressionResult:
    contexts = contexts or {}
    node = expression.root if isinstance(expression, ExpressionValue) else expression
    if isinstance(node, ExpressionRef):
        name = _registry_name(node.ref, "expressions")
        if name is None or name not in ir.expressions or name in seen:
            return UNKNOWN_RESULT
        return infer_expression(ir, ir.expressions[name].value, contexts, seen | {name})
    if isinstance(node, LiteralExpression):
        return _literal_result(node.value)
    if isinstance(node, DurationExpression):
        return DURATION_RESULT
    if isinstance(node, ContextExpression):
        context_type = contexts.get(node.context)
        if context_type is None:
            return UNKNOWN_RESULT
        resolved = _context_path_type(ir, context_type, node.path)
        return UNKNOWN_RESULT if resolved is None else _result_from_type(ir, resolved)
    if isinstance(node, ComparisonExpression):
        # A null test (equal / not-equal against the null literal) is boolean for any operand.
        if node.operator in {"equal", "not-equal"} and (
            _is_null_literal(node.left) or _is_null_literal(node.right)
        ):
            return BOOLEAN_RESULT
        left = infer_expression(ir, node.left, contexts, seen)
        right = infer_expression(ir, node.right, contexts, seen)
        if left.kind == "unknown" or right.kind == "unknown":
            return UNKNOWN_RESULT
        if left.kind != right.kind:
            return UNKNOWN_RESULT
        if left.kind == "temporal" and left.temporal_kind != right.temporal_kind:
            return UNKNOWN_RESULT
        if node.operator not in {"equal", "not-equal"} and left.kind not in {
            "number",
            "string",
            "temporal",
        }:
            return UNKNOWN_RESULT
        return BOOLEAN_RESULT
    if isinstance(node, LogicalExpression):
        results = [infer_expression(ir, item, contexts, seen) for item in node.values]
        return BOOLEAN_RESULT if all(item.kind == "boolean" for item in results) else UNKNOWN_RESULT
    if isinstance(node, UnaryExpression):
        result = infer_expression(ir, node.value, contexts, seen)
        return BOOLEAN_RESULT if result.kind == "boolean" else UNKNOWN_RESULT
    if isinstance(node, ArithmeticExpression):
        results = [infer_expression(ir, item, contexts, seen) for item in node.values]
        if all(item.kind == "number" for item in results):
            return NUMBER_RESULT
        if node.operator in {"add", "subtract"}:
            first = results[0]
            if first.kind == "temporal" and all(item.kind == "duration" for item in results[1:]):
                return first
        return UNKNOWN_RESULT
    if isinstance(node, NowExpression):
        return ExpressionResult("temporal", temporal_kind="instant")
    if isinstance(node, InTimeZoneExpression):
        return ExpressionResult("temporal", temporal_kind="zoned-date-time")
    if isinstance(node, DateExpression):
        return ExpressionResult("temporal", temporal_kind="date")
    if isinstance(node, TimeExpression):
        return ExpressionResult("temporal", temporal_kind="time")
    if isinstance(node, DateTimeExpression):
        return ExpressionResult("temporal", temporal_kind="date-time")
    if isinstance(node, InstantExpression):
        return ExpressionResult("temporal", temporal_kind="instant")
    if isinstance(node, YearMonthExpression):
        return ExpressionResult("temporal", temporal_kind="year-month")
    if isinstance(node, SpatialExpression):
        return ExpressionResult("number" if node.function == "area" else "geometry")
    if isinstance(node, (NullExpression, EmptyExpression, ExistsExpression)):
        return BOOLEAN_RESULT
    if isinstance(node, TextExpression):
        value = infer_expression(ir, node.value, contexts, seen)
        operand = infer_expression(ir, node.operand, contexts, seen)
        if value.kind == "unknown" or operand.kind == "unknown":
            return UNKNOWN_RESULT
        return BOOLEAN_RESULT if value.kind == operand.kind == "string" else UNKNOWN_RESULT
    assert_never(node)


def _walk_context(value: object, path: list[str]) -> object:
    current = _unwrap(value)
    for segment in path:
        if not isinstance(current, Mapping) or segment not in current:
            raise ValueError(f"expression context path segment {segment!r} does not resolve")
        current = _unwrap(current[segment])
    return current


def evaluate_expression(
    ir: DryvIR,
    expression: ExpressionValue | ExpressionRef,
    *,
    contexts: Mapping[str, object] | None = None,
    now: datetime | None = None,
    seen: frozenset[str] = frozenset(),
) -> object:
    contexts = contexts or {}
    stable_now = datetime.now(UTC) if now is None else now.astimezone(UTC)
    node = expression.root if isinstance(expression, ExpressionValue) else expression
    if isinstance(node, ExpressionRef):
        name = _registry_name(node.ref, "expressions")
        if name is None or name not in ir.expressions:
            raise ValueError(f"expression reference {node.ref!r} does not resolve")
        if name in seen:
            raise ValueError("expression reference cycle")
        return evaluate_expression(
            ir,
            ir.expressions[name].value,
            contexts=contexts,
            now=stable_now,
            seen=seen | {name},
        )
    if isinstance(node, LiteralExpression):
        return _unwrap(node.value)
    if isinstance(node, DurationExpression):
        return node.duration
    if isinstance(node, ContextExpression):
        if node.context not in contexts:
            raise ValueError(f"expression context {node.context!r} is not available")
        return _walk_context(contexts[node.context], node.path)
    if isinstance(node, NowExpression):
        return stable_now
    if isinstance(node, InTimeZoneExpression):
        value = evaluate_expression(ir, node.value, contexts=contexts, now=stable_now, seen=seen)
        if not isinstance(value, datetime) or value.tzinfo is None:
            raise ValueError("in-time-zone requires an instant or zoned date-time value")
        return value.astimezone(_timezone(node.time_zone))
    if isinstance(node, DateExpression):
        value = evaluate_expression(ir, node.value, contexts=contexts, now=stable_now, seen=seen)
        if not isinstance(value, datetime):
            raise ValueError("date requires a date-time value")
        return value.date()
    if isinstance(node, TimeExpression):
        value = evaluate_expression(ir, node.value, contexts=contexts, now=stable_now, seen=seen)
        if not isinstance(value, datetime):
            raise ValueError("time requires a date-time value")
        return value.timetz().replace(tzinfo=None)
    if isinstance(node, DateTimeExpression):
        value = evaluate_expression(ir, node.value, contexts=contexts, now=stable_now, seen=seen)
        if not isinstance(value, datetime) or value.tzinfo is None:
            raise ValueError("date-time requires a zoned date-time value")
        return value.replace(tzinfo=None)
    if isinstance(node, YearMonthExpression):
        value = evaluate_expression(ir, node.value, contexts=contexts, now=stable_now, seen=seen)
        if not isinstance(value, datetime):
            raise ValueError("year-month requires a date-time value")
        return date(value.year, value.month, 1)
    if isinstance(node, InstantExpression):
        value = evaluate_expression(ir, node.value, contexts=contexts, now=stable_now, seen=seen)
        if not isinstance(value, datetime) or value.tzinfo is None:
            raise ValueError("instant requires a zoned date-time value")
        return value.astimezone(UTC)
    if isinstance(node, UnaryExpression):
        value = evaluate_expression(ir, node.value, contexts=contexts, now=stable_now, seen=seen)
        if value is None:
            return None
        if not isinstance(value, bool):
            raise ValueError("not requires a boolean value")
        return not value
    if isinstance(node, LogicalExpression):
        values = [
            evaluate_expression(ir, item, contexts=contexts, now=stable_now, seen=seen)
            for item in node.values
        ]
        if not all(item is None or isinstance(item, bool) for item in values):
            raise ValueError(f"{node.operator} requires boolean values")
        # Three-valued logic: None is unknown. A decisive operand wins over an unknown one.
        decisive = node.operator == "or"
        if any(item is decisive for item in values):
            return decisive
        return None if any(item is None for item in values) else not decisive
    if isinstance(node, NullExpression):
        return (
            evaluate_expression(ir, node.value, contexts=contexts, now=stable_now, seen=seen)
            is None
        )
    if isinstance(node, EmptyExpression):
        value = evaluate_expression(ir, node.value, contexts=contexts, now=stable_now, seen=seen)
        if value is None:
            return None
        if not isinstance(value, (str, list, tuple, Mapping)):
            raise ValueError("is-empty requires a text or a collection")
        return len(value) == 0
    if isinstance(node, ExistsExpression):
        value = evaluate_expression(ir, node.value, contexts=contexts, now=stable_now, seen=seen)
        return value is not None and not (isinstance(value, (list, tuple)) and not value)
    if isinstance(node, TextExpression):
        value = evaluate_expression(ir, node.value, contexts=contexts, now=stable_now, seen=seen)
        operand = evaluate_expression(
            ir, node.operand, contexts=contexts, now=stable_now, seen=seen
        )
        if value is None or operand is None:
            return None
        if not isinstance(value, str) or not isinstance(operand, str):
            raise ValueError(f"{node.function} requires text values")
        if node.function == "contains":
            return operand in value
        return (
            value.startswith(operand) if node.function == "starts-with" else value.endswith(operand)
        )
    if isinstance(node, ComparisonExpression):
        left = cast(
            Any, evaluate_expression(ir, node.left, contexts=contexts, now=stable_now, seen=seen)
        )
        right = cast(
            Any, evaluate_expression(ir, node.right, contexts=contexts, now=stable_now, seen=seen)
        )
        if node.operator == "equal":
            return type(left) is type(right) and left == right
        if node.operator == "not-equal":
            return not (type(left) is type(right) and left == right)
        if left is None or right is None:
            # Ordering against null is unknown, never false: `not` keeps it unknown.
            return None
        operations = {
            "less-than": lambda: left < right,
            "less-than-or-equal": lambda: left <= right,
            "greater-than": lambda: left > right,
            "greater-than-or-equal": lambda: left >= right,
        }
        return operations[node.operator]()
    if isinstance(node, ArithmeticExpression):
        values = [
            cast(Any, evaluate_expression(ir, item, contexts=contexts, now=stable_now, seen=seen))
            for item in node.values
        ]
        result: Any = values[0]
        for value in values[1:]:
            if node.operator in {"add", "subtract"} and isinstance(result, (date, datetime)):
                from dryv.engine.contracts.semantic import TemporalDuration

                if not isinstance(value, TemporalDuration):
                    raise ValueError(f"{node.operator} temporal values require durations")
                result = _apply_duration(result, value, 1 if node.operator == "add" else -1)
            elif node.operator == "add":
                result = result + value
            elif node.operator == "subtract":
                result = result - value
            elif node.operator == "multiply":
                result = result * value
            else:
                result = result / value
        return result
    if isinstance(node, SpatialExpression):
        raise ValueError("spatial functions require a database generated column")
    assert_never(node)


def expression_reference_diagnostics(
    ir: DryvIR,
    reference: ExpressionRef,
    *,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    name = _registry_name(reference.ref, "expressions")
    if name is not None and name in ir.expressions:
        return []
    return [
        _error(
            "ir.expression.unresolved_reference",
            f"expression reference {reference.ref!r} does not resolve",
            path,
        )
    ]


def result_compatible_with_type(
    ir: DryvIR,
    result: ExpressionResult,
    expected: TypeExpression,
) -> bool:
    expected_result = _result_from_type(ir, expected)
    if (
        result.type is not None
        and expected_result.type is not None
        and result.type == expected_result.type
    ):
        return True
    if result.kind != expected_result.kind:
        return False
    if result.kind == "temporal":
        return result.temporal_kind == expected_result.temporal_kind
    return result.kind not in {"unknown", "value"}


def validate_expression_result(
    ir: DryvIR,
    reference: ExpressionRef,
    *,
    contexts: Mapping[str, TypeExpression] | None,
    expected: str | TypeExpression,
    path: str,
    code: str,
    message: str,
) -> list[RuntimeIRDiagnostic]:
    unresolved = expression_reference_diagnostics(ir, reference, path=path)
    if unresolved:
        return unresolved
    result = infer_expression(ir, reference, contexts)
    compatible = (
        result.kind == expected
        if isinstance(expected, str)
        else result_compatible_with_type(ir, result, expected)
    )
    if compatible:
        return []
    return [_error(code, message, path)]
