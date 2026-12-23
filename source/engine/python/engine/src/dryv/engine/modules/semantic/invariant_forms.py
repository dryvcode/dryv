"""Target-neutral forms of schema invariants, so templates never walk expression trees."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, TypeAlias

from dryv.engine.contracts.semantic import (
    ArithmeticExpression,
    CanonicalValue,
    ComparisonExpression,
    ContextExpression,
    DryvIR,
    ExpressionRef,
    ExpressionValue,
    LiteralExpression,
    LogicalExpression,
)
from dryv.engine.contracts.semantic.definitions.expressions import SpatialExpression

FormKind: TypeAlias = Literal["comparison", "all", "any", "any-of-all", "all-of-any", "opaque"]
ArithmeticOperator: TypeAlias = Literal["add", "subtract", "multiply", "divide"]


@dataclass(frozen=True, slots=True)
class InvariantTerm:
    """A top-level field of the schema, or a literal value."""

    kind: Literal["field", "literal"]
    field: str | None = None
    value: CanonicalValue | None = None


@dataclass(frozen=True, slots=True)
class InvariantOperand:
    kind: Literal["field", "literal", "arithmetic"]
    field: str | None = None
    value: CanonicalValue | None = None
    operator: ArithmeticOperator | None = None
    terms: tuple[InvariantTerm, ...] = ()


@dataclass(frozen=True, slots=True)
class InvariantComparison:
    left: InvariantOperand
    operator: str
    right: InvariantOperand


@dataclass(frozen=True, slots=True)
class InvariantForm:
    """`any-of-all`: one of several groups of comparisons holds, each group needing all of its comparisons
    (exactly one key set is any-of-all). `all-of-any` is the reverse (at most one key set). The groups are
    in `groups`; a bare comparison among them is a group of one."""

    kind: FormKind
    comparisons: tuple[InvariantComparison, ...] = ()
    groups: tuple[tuple[InvariantComparison, ...], ...] = ()


OPAQUE = InvariantForm("opaque")


class _Opaque(Exception):
    pass


def invariant_form(ir: DryvIR, rule: ExpressionRef | ExpressionValue) -> InvariantForm:
    """The simplest form of a rule: one comparison, all/any of comparisons, or opaque."""

    node = _resolve(ir, rule)
    try:
        if isinstance(node, ComparisonExpression):
            return InvariantForm("comparison", (_comparison(ir, node),))
        if isinstance(node, LogicalExpression):
            comparisons = []
            groups: list[tuple[InvariantComparison, ...]] = []
            inner = "or" if node.operator == "and" else "and"
            for value in node.values:
                child = _resolve(ir, value)
                if isinstance(child, ComparisonExpression):
                    comparisons.append(_comparison(ir, child))
                    groups.append((comparisons[-1],))
                elif isinstance(child, LogicalExpression) and child.operator == inner:
                    members = [_resolve(ir, item) for item in child.values]
                    if not all(isinstance(item, ComparisonExpression) for item in members):
                        return OPAQUE
                    groups.append(
                        tuple(
                            _comparison(ir, item)
                            for item in members
                            if isinstance(item, ComparisonExpression)
                        )
                    )
                else:
                    return OPAQUE
            if len(comparisons) == len(node.values):
                return InvariantForm("all" if node.operator == "and" else "any", tuple(comparisons))
            kind: FormKind = "all-of-any" if node.operator == "and" else "any-of-all"
            return InvariantForm(kind, groups=tuple(groups))
    except _Opaque:
        return OPAQUE
    return OPAQUE


def _resolve(
    ir: DryvIR, value: ExpressionRef | ExpressionValue, seen: frozenset[str] = frozenset()
) -> object:
    node: object = value.root if isinstance(value, ExpressionValue) else value
    while isinstance(node, ExpressionRef):
        name = node.ref.removeprefix("#/expressions/")
        declaration = ir.expressions.get(name)
        if declaration is None or name in seen:
            raise _Opaque
        seen = seen | {name}
        node = declaration.value.root
    return node


def _comparison(ir: DryvIR, node: ComparisonExpression) -> InvariantComparison:
    return InvariantComparison(
        left=_operand(ir, node.left),
        operator=node.operator,
        right=_operand(ir, node.right),
    )


def _term(ir: DryvIR, value: ExpressionValue) -> InvariantTerm:
    node = _resolve(ir, value)
    if isinstance(node, ContextExpression):
        if node.context != "value" or len(node.path) != 1:
            raise _Opaque
        return InvariantTerm("field", field=node.path[0])
    if isinstance(node, LiteralExpression):
        return InvariantTerm("literal", value=node.value)
    raise _Opaque


def _operand(ir: DryvIR, value: ExpressionValue) -> InvariantOperand:
    node = _resolve(ir, value)
    if isinstance(node, ArithmeticExpression):
        terms = tuple(_term(ir, item) for item in node.values)
        return InvariantOperand("arithmetic", operator=node.operator, terms=terms)
    term = _term(ir, value)
    return InvariantOperand(term.kind, field=term.field, value=term.value)


@dataclass(frozen=True, slots=True)
class IndexCondition:
    field: str
    equal: bool
    value: bool | None


def index_conditions(ir: DryvIR, rule: ExpressionRef) -> tuple[IndexCondition, ...]:
    """Only a conjunction of field-to-null or field-to-boolean comparisons is portable."""
    form = invariant_form(ir, rule)
    if form.kind not in ("comparison", "all"):
        return ()
    result: list[IndexCondition] = []
    for comparison in form.comparisons:
        left, right = comparison.left, comparison.right
        if left.kind == "literal":
            left, right = right, left
        if (
            left.kind != "field"
            or left.field is None
            or right.kind != "literal"
            or right.value is None
            or comparison.operator not in ("equal", "not-equal")
        ):
            return ()
        value = right.value.root
        if value is not None and not isinstance(value, bool):
            return ()
        result.append(IndexCondition(left.field, comparison.operator == "equal", value))
    return tuple(result)


def null_condition(ir: DryvIR, rule: ExpressionRef) -> tuple[str, bool] | None:
    """The `(field, is_null)` condition of a partial index, when that single test is all it says."""
    terms = index_conditions(ir, rule)
    if len(terms) != 1 or terms[0].value is not None:
        return None
    return terms[0].field, terms[0].equal


def spatial_calculation(ir: DryvIR, rule: ExpressionRef) -> SpatialExpression | None:
    try:
        node = _resolve(ir, rule)
    except _Opaque:
        return None
    return node if isinstance(node, SpatialExpression) else None
