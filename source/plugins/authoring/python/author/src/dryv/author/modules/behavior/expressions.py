"""Named, owned expression declarations and the ``expression`` builder namespace."""

from __future__ import annotations

from dryv.author.contracts import (
    ArithmeticExpressionState,
    CanonicalValue,
    ComparisonExpressionState,
    ContextExpressionState,
    ConvertExpressionState,
    DurationExpressionState,
    ExpressionNodeState,
    ExpressionState,
    InTimeZoneExpressionState,
    LiteralExpressionState,
    LogicalExpressionState,
    NoteState,
    NowExpressionState,
    SpatialExpressionState,
    SpatialFunction,
    TemporalDurationState,
    UnaryExpressionState,
)
from dryv.author.modules.foundation.core import (
    AuthoringError,
    Declaration,
    MetadataMixin,
    Ref,
    as_decl_ref,
    require_text,
)


class ExpressionDeclaration(Declaration, MetadataMixin):
    """A bounded, portable computation or condition. Register it to make it reusable."""

    def __init__(self, node: ExpressionNodeState) -> None:
        super().__init__("expression")
        self._node = node
        self._description: str | None = None
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []

    def description(self, value: str) -> ExpressionDeclaration:
        self._description = require_text(value, "expression description")
        return self

    def node(self) -> ExpressionNodeState:
        return self._node

    def to_state(self) -> ExpressionState:
        return ExpressionState(
            value=self._node,
            group=self._owner_group(),
            feature=self._owner_feature(),
            tags=self._metadata_tags(),
            roles=self._metadata_roles(),
            notes=self._metadata_explanations(),
            description=self._description,
        )


ExpressionInput = ExpressionDeclaration | Ref


def _inline(value: ExpressionInput) -> ExpressionNodeState:
    # Declarations are inlined; registered handles are referenced (same as the TS author).
    if isinstance(value, ExpressionDeclaration):
        return value.node()
    return as_decl_ref(value, frozenset({"expression"}), "expression operand")


def value(input: CanonicalValue) -> ExpressionDeclaration:
    return ExpressionDeclaration(LiteralExpressionState(input))


def context(name: str, *path: str) -> ExpressionDeclaration:
    for segment in path:
        require_text(segment, "expression context path segment")
    return ExpressionDeclaration(
        ContextExpressionState(require_text(name, "expression context"), path)
    )


def duration(**units: int) -> ExpressionDeclaration:
    allowed = {"years", "months", "days", "hours", "minutes", "seconds", "milliseconds"}
    unknown = set(units) - allowed
    if unknown:
        raise AuthoringError(f"unknown duration units: {', '.join(sorted(unknown))}")
    if any(not isinstance(amount, int) or amount < 0 for amount in units.values()):
        raise AuthoringError("expression duration units must be non-negative integers")
    if not any(units.values()):
        raise AuthoringError("expression duration requires at least one positive unit")
    return ExpressionDeclaration(DurationExpressionState(TemporalDurationState(**units)))


def _comparison(
    operator: str, left: ExpressionInput, right: ExpressionInput
) -> ExpressionDeclaration:
    return ExpressionDeclaration(ComparisonExpressionState(operator, _inline(left), _inline(right)))


def _variadic(
    operator: str, values: tuple[ExpressionInput, ...], logical: bool
) -> ExpressionDeclaration:
    if len(values) < 2:
        raise AuthoringError(f"{operator} expression requires at least two values")
    nodes = tuple(_inline(item) for item in values)
    if logical:
        return ExpressionDeclaration(LogicalExpressionState(operator, nodes))
    return ExpressionDeclaration(ArithmeticExpressionState(operator, nodes))


class _ExpressionApi:
    """Comparison, arithmetic, logical and temporal expression builders."""

    value = staticmethod(value)
    context = staticmethod(context)
    duration = staticmethod(duration)

    @staticmethod
    def spatial(function: SpatialFunction, field: str) -> ExpressionDeclaration:
        return ExpressionDeclaration(
            SpatialExpressionState(function, require_text(field, "geometry field"))
        )

    @staticmethod
    def equal(left: ExpressionInput, right: ExpressionInput) -> ExpressionDeclaration:
        return _comparison("equal", left, right)

    @staticmethod
    def not_equal(left: ExpressionInput, right: ExpressionInput) -> ExpressionDeclaration:
        return _comparison("not-equal", left, right)

    @staticmethod
    def less_than(left: ExpressionInput, right: ExpressionInput) -> ExpressionDeclaration:
        return _comparison("less-than", left, right)

    @staticmethod
    def less_than_or_equal(left: ExpressionInput, right: ExpressionInput) -> ExpressionDeclaration:
        return _comparison("less-than-or-equal", left, right)

    @staticmethod
    def greater_than(left: ExpressionInput, right: ExpressionInput) -> ExpressionDeclaration:
        return _comparison("greater-than", left, right)

    @staticmethod
    def greater_than_or_equal(
        left: ExpressionInput, right: ExpressionInput
    ) -> ExpressionDeclaration:
        return _comparison("greater-than-or-equal", left, right)

    @staticmethod
    def add(*values: ExpressionInput) -> ExpressionDeclaration:
        return _variadic("add", values, logical=False)

    @staticmethod
    def subtract(*values: ExpressionInput) -> ExpressionDeclaration:
        return _variadic("subtract", values, logical=False)

    @staticmethod
    def multiply(*values: ExpressionInput) -> ExpressionDeclaration:
        return _variadic("multiply", values, logical=False)

    @staticmethod
    def divide(*values: ExpressionInput) -> ExpressionDeclaration:
        return _variadic("divide", values, logical=False)

    @staticmethod
    def all_of(*values: ExpressionInput) -> ExpressionDeclaration:
        return _variadic("and", values, logical=True)

    @staticmethod
    def any_of(*values: ExpressionInput) -> ExpressionDeclaration:
        return _variadic("or", values, logical=True)

    @staticmethod
    def not_(input: ExpressionInput) -> ExpressionDeclaration:
        return ExpressionDeclaration(UnaryExpressionState("not", _inline(input)))

    @staticmethod
    def now() -> ExpressionDeclaration:
        return ExpressionDeclaration(NowExpressionState())

    @staticmethod
    def in_time_zone(input: ExpressionInput, time_zone: str) -> ExpressionDeclaration:
        return ExpressionDeclaration(
            InTimeZoneExpressionState(
                _inline(input), require_text(time_zone, "expression time zone")
            )
        )

    @staticmethod
    def date(input: ExpressionInput) -> ExpressionDeclaration:
        return ExpressionDeclaration(ConvertExpressionState("date", _inline(input)))

    @staticmethod
    def time(input: ExpressionInput) -> ExpressionDeclaration:
        return ExpressionDeclaration(ConvertExpressionState("time", _inline(input)))

    @staticmethod
    def date_time(input: ExpressionInput) -> ExpressionDeclaration:
        return ExpressionDeclaration(ConvertExpressionState("date-time", _inline(input)))

    @staticmethod
    def instant(input: ExpressionInput) -> ExpressionDeclaration:
        return ExpressionDeclaration(ConvertExpressionState("instant", _inline(input)))

    @staticmethod
    def year_month(input: ExpressionInput) -> ExpressionDeclaration:
        return ExpressionDeclaration(ConvertExpressionState("year-month", _inline(input)))


expression = _ExpressionApi()
