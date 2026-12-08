"""Typed public expressions preserve dependencies and existing expression nodes."""

import pytest

from dryv.author import dryv
from dryv.author.contracts import ExpressionState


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
    instant = group.property("Instant", dryv.Property.temporal.instant())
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
