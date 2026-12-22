from __future__ import annotations

from dryv.engine.contracts.semantic import (
    ArithmeticExpression,
    ArrayTypeExpression,
    ComparisonExpression,
    ContextExpression,
    DateExpression,
    DateTimeExpression,
    DurationExpression,
    ExpressionRef,
    ExpressionValue,
    GenericApplicationExpression,
    InstantExpression,
    InTimeZoneExpression,
    LiteralExpression,
    LogicalExpression,
    NullableTypeExpression,
    ObjectTypeExpression,
    RecordTypeExpression,
    ReferenceTypeExpression,
    TimeExpression,
    TupleTypeExpression,
    TypeExpression,
    UnaryExpression,
    UnionTypeExpression,
    YearMonthExpression,
)
from dryv.engine.contracts.semantic.definitions.constraints import TemporalValue
from dryv.engine.contracts.semantic.definitions.expressions import (
    EmptyExpression,
    ExistsExpression,
    NullExpression,
    TextExpression,
)
from dryv.engine.modules.generation.planning.models import SubjectIdentity

from .reference_identity import _add_raw_ref, _add_reference


def _temporal_value_refs(value: TemporalValue | None, target: set[SubjectIdentity]) -> None:
    if value is not None and isinstance(value.root, ExpressionRef):
        _add_reference(target, value.root)


def _type_expression_refs(value: TypeExpression, target: set[SubjectIdentity]) -> None:
    node = value.root
    if isinstance(node, ReferenceTypeExpression):
        _add_raw_ref(target, node.ref)
    elif isinstance(node, ArrayTypeExpression):
        _type_expression_refs(node.items, target)
    elif isinstance(node, TupleTypeExpression):
        for item in node.items:
            _type_expression_refs(item, target)
    elif isinstance(node, RecordTypeExpression):
        _type_expression_refs(node.keys, target)
        _type_expression_refs(node.values, target)
    elif isinstance(node, ObjectTypeExpression):
        for item in node.fields.values():
            _type_expression_refs(item, target)
    elif isinstance(node, UnionTypeExpression):
        for item in node.members:
            _type_expression_refs(item, target)
    elif isinstance(node, GenericApplicationExpression):
        _add_raw_ref(target, node.target)
        for item in node.arguments:
            _type_expression_refs(item, target)
    elif isinstance(node, NullableTypeExpression):
        _type_expression_refs(node.value, target)


def _expression_value_refs(value: ExpressionValue, target: set[SubjectIdentity]) -> None:
    node = value.root
    if isinstance(node, ExpressionRef):
        _add_reference(target, node)
    elif isinstance(node, ComparisonExpression):
        _expression_value_refs(node.left, target)
        _expression_value_refs(node.right, target)
    elif isinstance(node, (ArithmeticExpression, LogicalExpression)):
        for item in node.values:
            _expression_value_refs(item, target)
    elif isinstance(node, TextExpression):
        _expression_value_refs(node.value, target)
        _expression_value_refs(node.operand, target)
    elif isinstance(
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
        _expression_value_refs(node.value, target)
    elif isinstance(node, (LiteralExpression, ContextExpression, DurationExpression)):
        return
