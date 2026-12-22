"""Named, owned expression declarations and the ``expression`` builder namespace."""

from __future__ import annotations

from typing import Literal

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
    ProbeExpressionState,
    SpatialExpressionState,
    SpatialFunction,
    TemporalDurationState,
    TextExpressionState,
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
        self._unknown: Literal["false", "true"] | None = None

    def unknown(self, outcome: Literal["false", "true"]) -> ExpressionDeclaration:
        """What an unknown result means where this expression decides something.

        Omitted means `"false"`: a record with a null where the rule looks is not matched.
        It applies to the registered expression; an inlined copy decides by its parent.
        """
        self._unknown = unknown_outcome(outcome)
        return self

    def description(self, value: str) -> ExpressionDeclaration:
        self._description = require_text(value, "expression description")
        return self

    def node(self) -> ExpressionNodeState:
        return self._node

    # Operators build contracts; they never evaluate. `==` stays identity so declarations remain
    # usable as dictionary keys; use `.equal(...)` to compare. A truth test is refused.

    def __and__(self, other: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.all_of(self, _operand(other))

    def __or__(self, other: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.any_of(self, _operand(other))

    def __invert__(self) -> ExpressionDeclaration:
        return _ExpressionApi.not_(self)

    def __add__(self, other: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.add(self, _operand(other))

    def __sub__(self, other: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.subtract(self, _operand(other))

    def __mul__(self, other: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.multiply(self, _operand(other))

    def __truediv__(self, other: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.divide(self, _operand(other))

    def __lt__(self, other: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.less_than(self, _operand(other))

    def __le__(self, other: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.less_than_or_equal(self, _operand(other))

    def __gt__(self, other: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.greater_than(self, _operand(other))

    def __ge__(self, other: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.greater_than_or_equal(self, _operand(other))

    def equal(self, other: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.equal(self, _operand(other))

    def not_equal(self, other: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.not_equal(self, _operand(other))

    def between(self, low: ExpressionOperand, high: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.between(self, _operand(low), _operand(high))

    def among(self, *options: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.among(self, *(_operand(item) for item in options))

    def is_null(self) -> ExpressionDeclaration:
        return _ExpressionApi.is_null(self)

    def is_not_null(self) -> ExpressionDeclaration:
        return _ExpressionApi.is_not_null(self)

    def is_empty(self) -> ExpressionDeclaration:
        return _ExpressionApi.is_empty(self)

    def exists(self) -> ExpressionDeclaration:
        return _ExpressionApi.exists(self)

    def contains(self, operand: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.contains(self, _operand(operand))

    def starts_with(self, operand: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.starts_with(self, _operand(operand))

    def ends_with(self, operand: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.ends_with(self, _operand(operand))

    def iff(self, other: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.iff(self, _operand(other))

    def implies(self, other: ExpressionOperand) -> ExpressionDeclaration:
        return _ExpressionApi.implies(self, _operand(other))

    def __bool__(self) -> bool:
        raise TypeError(
            "An expression is a contract, not a truth value; combine with & | ~ or "
            "expression.all_of, any_of and not_ instead of Python and, or, not and if"
        )

    def to_state(self) -> ExpressionState:
        return ExpressionState(
            value=self._node,
            group=self._owner_group(),
            feature=self._owner_feature(),
            tags=self._metadata_tags(),
            roles=self._metadata_roles(),
            notes=self._metadata_explanations(),
            description=self._description,
            unknown=self._unknown,
        )


ExpressionInput = ExpressionDeclaration | Ref
ExpressionOperand = ExpressionDeclaration | Ref | CanonicalValue


def _operand(value: ExpressionOperand) -> ExpressionInput:
    """A plain scalar beside an expression is a literal; everything else passes through."""
    if isinstance(value, (ExpressionDeclaration, Ref)):
        return value
    return ExpressionDeclaration(LiteralExpressionState(value))


def unknown_outcome(outcome: str) -> Literal["false", "true"]:
    if outcome not in ("false", "true"):
        raise AuthoringError("an unknown outcome is 'false' or 'true'")
    return outcome  # type: ignore[return-value]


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


def _text(
    function: Literal["contains", "starts-with", "ends-with"],
    value: ExpressionInput,
    operand: ExpressionInput,
) -> ExpressionDeclaration:
    return ExpressionDeclaration(TextExpressionState(function, _inline(value), _inline(operand)))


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
    def between(
        value: ExpressionInput, low: ExpressionInput, high: ExpressionInput
    ) -> ExpressionDeclaration:
        """`low <= value <= high`, both ends included; unknown when any operand is null."""
        return _ExpressionApi.all_of(
            _ExpressionApi.greater_than_or_equal(value, low),
            _ExpressionApi.less_than_or_equal(value, high),
        )

    @staticmethod
    def among(value: ExpressionInput, *options: ExpressionInput) -> ExpressionDeclaration:
        """Equal to any listed option; one option is a plain comparison."""
        if not options:
            raise AuthoringError("among requires at least one option")
        if len(options) == 1:
            return _ExpressionApi.equal(value, options[0])
        return _ExpressionApi.any_of(*(_ExpressionApi.equal(value, item) for item in options))

    @staticmethod
    def is_null(value: ExpressionInput) -> ExpressionDeclaration:
        """True exactly when the value is null; never unknown, unlike `equal(value, null)` in SQL."""
        return ExpressionDeclaration(ProbeExpressionState("is-null", _inline(value)))

    @staticmethod
    def is_not_null(value: ExpressionInput) -> ExpressionDeclaration:
        return _ExpressionApi.not_(_ExpressionApi.is_null(value))

    @staticmethod
    def is_empty(value: ExpressionInput) -> ExpressionDeclaration:
        """True for an empty text or a collection with no member; unknown for a null value."""
        return ExpressionDeclaration(ProbeExpressionState("is-empty", _inline(value)))

    @staticmethod
    def exists(value: ExpressionInput) -> ExpressionDeclaration:
        """True when the related record or collection member the value names is present."""
        return ExpressionDeclaration(ProbeExpressionState("exists", _inline(value)))

    @staticmethod
    def contains(value: ExpressionInput, operand: ExpressionInput) -> ExpressionDeclaration:
        """Case-sensitive text match; unknown when the value or operand is null."""
        return _text("contains", value, operand)

    @staticmethod
    def starts_with(value: ExpressionInput, operand: ExpressionInput) -> ExpressionDeclaration:
        return _text("starts-with", value, operand)

    @staticmethod
    def ends_with(value: ExpressionInput, operand: ExpressionInput) -> ExpressionDeclaration:
        return _text("ends-with", value, operand)

    @staticmethod
    def unknown(
        value: ExpressionDeclaration, outcome: Literal["false", "true"]
    ) -> ExpressionDeclaration:
        """Declare what unknown means where `value` decides something (default `"false"`)."""
        if not isinstance(value, ExpressionDeclaration):
            raise AuthoringError("unknown applies to an expression declaration")
        return value.unknown(outcome)

    @staticmethod
    def iff(left: ExpressionInput, right: ExpressionInput) -> ExpressionDeclaration:
        """Both true or both false. Wrap nullable operands in `is_null` to keep it two-valued."""
        return _ExpressionApi.any_of(
            _ExpressionApi.all_of(left, right),
            _ExpressionApi.all_of(_ExpressionApi.not_(left), _ExpressionApi.not_(right)),
        )

    @staticmethod
    def implies(left: ExpressionInput, right: ExpressionInput) -> ExpressionDeclaration:
        return _ExpressionApi.any_of(_ExpressionApi.not_(left), right)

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
