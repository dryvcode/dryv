"""Typed public expressions preserve dependencies and existing expression nodes."""

import pytest

from dryv.author import dryv
from dryv.author.contracts import ExpressionState, LiteralExpressionState


def test_temporal_helpers_are_available_through_the_public_facade() -> None:
    group = dryv.Group("temporal_expressions")
    now = dryv.expression.now()
    zoned = dryv.expression.in_time_zone(now, "Africa/Nairobi")
    group.computation("Now", now)
    group.computation("Zoned", zoned)
    group.computation("Date", dryv.expression.date(zoned))
    group.computation("Time", dryv.expression.time(zoned))
    group.computation("DateTime", dryv.expression.date_time(zoned))
    group.computation("Instant", dryv.expression.instant(zoned))
    group.computation("YearMonth", dryv.expression.year_month(zoned))
    group.computation("Duration", dryv.expression.duration(days=1, milliseconds=500))
    snapshot = dryv.App("temporal_expressions").groups(group).snapshot()
    assert (
        len([item for item in snapshot.declarations if isinstance(item.state, ExpressionState)])
        == 8
    )


def test_variadic_arithmetic_preserves_every_operand_context() -> None:
    group = dryv.Group("variadic_expressions")
    number = group.property("Number", dryv.Property.integer())

    class First(dryv.Context):
        value = dryv.slot(number)

    class Other(dryv.Context):
        value = dryv.slot(number)

    other = dryv.Environment(Other)
    with pytest.raises(dryv.AuthoringError, match="context"):
        group.computation(
            "Foreign",
            contexts=First,
            output=number,
            build=lambda env: dryv.expression.add(
                env.field(First.value), dryv.expression.value(1), other.field(Other.value)
            ),
        )


def test_registered_expression_operands_preserve_references_and_reachability() -> None:
    group = dryv.Group("expression_references")
    source = dryv.Group("expression_source")
    threshold = source.computation("Threshold", dryv.expression.value(2))
    group.expression(
        "Above",
        dryv.expression.greater_than(
            dryv.expression.value(3), dryv.expression.reference(threshold)
        ),
    )
    app = dryv.App("references").groups(group)
    with pytest.raises(dryv.AuthoringError, match="not reachable"):
        app.snapshot()
    assert app.groups(source).snapshot()


@pytest.mark.parametrize("days", [0, -1])
def test_duration_helpers_keep_existing_nonzero_positive_unit_contract(days: int) -> None:
    with pytest.raises(dryv.AuthoringError, match=r"positive|non-negative"):
        dryv.expression.duration(days=days)


def test_temporal_conversion_cannot_erase_a_context_dependency() -> None:
    group = dryv.Group("temporal_context")
    instant = group.property("Instant", dryv.Property.temporal.instant().precision("millisecond"))
    date = group.property("Date", dryv.Property.temporal.date())

    class Clock(dryv.Context):
        at = dryv.slot(instant)

    class Other(dryv.Context):
        at = dryv.slot(instant)

    foreign = dryv.Environment(Other)
    with pytest.raises(dryv.AuthoringError, match="different context"):
        group.computation(
            "Foreign",
            contexts=Clock,
            output=date,
            build=lambda context: dryv.expression.date(foreign.field(Other.at)),
        )


def test_condition_references_cannot_erase_required_context() -> None:
    group = dryv.Group("condition_context")
    boolean = group.property("Flag", dryv.Property.boolean())

    class Flags(dryv.Context):
        enabled = dryv.slot(boolean)

    enabled = group.expression(
        "Enabled", contexts=Flags, build=lambda env: env.field(Flags.enabled)
    )
    with pytest.raises(dryv.AuthoringError, match="Contextual values"):
        group.expression("Unbound", dryv.expression.not_(dryv.expression.reference(enabled)))


def test_structured_expression_literals_are_detached_and_checked_recursively() -> None:
    group = dryv.Group("literal_objects")
    payload = {"values": [1, 2]}
    group.computation("Object", dryv.expression.value(payload))
    group.computation("Array", dryv.expression.value([True, False]))
    payload["values"].append(3)
    state = next(
        item.state
        for item in dryv.App("literals").groups(group).snapshot().declarations
        if item.name == "Object"
    )
    assert isinstance(state, ExpressionState)
    assert isinstance(state.value, LiteralExpressionState)
    assert state.value.value == {"values": [1, 2]}
    with pytest.raises(dryv.AuthoringError, match="canonical"):
        dryv.expression.value({"bad": object()})


def test_contextual_computations_can_be_referenced_without_erasing_contexts() -> None:
    group = dryv.Group("computation_operands")
    number = group.property("Number", dryv.Property.integer())

    class Input(dryv.Context):
        value = dryv.slot(number)

    identity = group.computation(
        "Identity", contexts=Input, output=number, build=lambda env: env.field(Input.value)
    )
    group.computation(
        "Double",
        contexts=Input,
        output=number,
        build=lambda env: dryv.expression.add(
            dryv.expression.reference(identity), env.field(Input.value)
        ),
    )
    with pytest.raises(dryv.AuthoringError, match="Contextual values"):
        group.computation("Unbound", dryv.expression.reference(identity))
    assert dryv.App("computations").groups(group).snapshot()


def test_expression_and_calculation_metadata_use_owned_declarations() -> None:
    group = dryv.Group("expression_metadata")
    allowed = group.expression("Allowed", dryv.expression.value(True))
    count = group.computation("Count", dryv.expression.value(3))
    allowed.description("A condition").tags("public").explain(dryv.Explanation.Kind.HINT, "A rule")
    count.description("A calculation").tags("before")
    app = dryv.App("metadata").groups(group)
    before = app.snapshot()
    count.tags("after")
    first = next(item.state for item in before.declarations if item.name == "Count")
    latest = next(item.state for item in app.snapshot().declarations if item.name == "Count")
    assert isinstance(first, ExpressionState) and isinstance(latest, ExpressionState)
    assert first.tags == ("before",) and latest.tags == ("after",)
    assert first.description == "A calculation"


def test_mixed_arithmetic_keeps_literal_types_without_fabricating_coercions() -> None:
    from dryv.author.contracts import ArithmeticExpressionState

    group = dryv.Group("mixed_numeric")
    integer = dryv.expression.value(1)
    decimal = dryv.expression.value(2.5)
    group.computation("Mixed", dryv.expression.add(integer, decimal))
    state = next(
        item.state
        for item in dryv.App("mixed_numeric").groups(group).snapshot().declarations
        if item.name == "Mixed"
    )
    assert isinstance(state, ExpressionState) and isinstance(state.value, ArithmeticExpressionState)
    left, right = state.value.values
    assert isinstance(left, LiteralExpressionState) and type(left.value) is int
    assert isinstance(right, LiteralExpressionState) and type(right.value) is float
