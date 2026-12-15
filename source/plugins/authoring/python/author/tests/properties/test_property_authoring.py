"""Public property gaps: authoring capture only, compilation is a separate pass."""

from collections.abc import Callable
from typing import cast

import pytest

from dryv.author import dryv
from dryv.author.contracts import TemporalPropertyState


def test_temporal_relative_rules_accept_authored_offsets_and_preserve_reusable_specs() -> None:
    domain = dryv.Group("temporal")
    instant = dryv.Property.temporal.instant().precision("millisecond")
    domain.property("Base", instant)
    domain.property("Recent", instant.past(dryv.Property.temporal.offset(days=7)))
    domain.property("Soon", instant.future(dryv.Property.temporal.offset(seconds=0.5)))
    states = {
        declaration.name: declaration.state
        for declaration in dryv.App("temporal").groups(domain).snapshot().declarations
        if isinstance(declaration.state, TemporalPropertyState)
    }
    assert states["Base"].past is None
    assert states["Base"].future is None
    recent, soon = states["Recent"].past, states["Soon"].future
    assert recent is not None and recent is not True
    assert soon is not None and soon is not True
    assert recent.days == 7
    assert soon.seconds == 0.5


def test_temporal_bounds_accept_registered_calculation_handles() -> None:
    domain = dryv.Group("bounds")
    earliest = domain.computation("Earliest", dryv.expression.value("2020-01-01"))
    domain.property("Date", dryv.Property.temporal.date().between(min=earliest, max="2030-01-01"))
    declaration = next(
        item
        for item in dryv.App("bounds").groups(domain).snapshot().declarations
        if item.name == "Date"
    )
    assert isinstance(declaration.state, TemporalPropertyState)
    assert declaration.state.range is not None
    assert declaration.state.range.min == earliest.ref.ref()
    assert declaration.state.range.max == "2030-01-01"


@pytest.mark.parametrize("value", [-1, float("nan"), float("inf"), True])
def test_temporal_offsets_reject_invalid_second_components(value: float) -> None:
    with pytest.raises(dryv.AuthoringError, match="finite nonnegative"):
        dryv.Property.temporal.offset(seconds=value)


def test_temporal_offsets_reject_empty_and_fractional_calendar_components() -> None:
    with pytest.raises(dryv.AuthoringError, match="at least one"):
        dryv.Property.temporal.offset()
    construct = cast(Callable[..., object], dryv.Property.temporal.offset)
    with pytest.raises(dryv.AuthoringError, match="integers"):
        construct(days=0.5)


def test_temporal_direction_rejects_false_in_untyped_consumers() -> None:
    past = cast(Callable[[object], object], dryv.Property.temporal.instant().past)
    with pytest.raises(dryv.AuthoringError, match="True or an authored"):
        past(False)


def test_score_has_a_public_typed_factory() -> None:
    domain = dryv.Group("scores")
    domain.property("Score", dryv.Property.number.score(min=10, max=200))
    assert [item.name for item in dryv.App("scores").groups(domain).snapshot().declarations] == [
        "Score"
    ]


def test_records_and_tuples_accept_public_schema_declarations() -> None:
    from typing import assert_type

    domain = dryv.Group("structured_properties")
    text = domain.property("Text", dryv.Property.string())

    @domain.schema("Contact")
    class Contact(dryv.Schema):
        name = dryv.Field(text)

    assert_type(
        domain.property("Record", dryv.Property.record(text, Contact)),
        dryv.Property[dict[str, Contact]],
    )
    assert_type(
        domain.property("Single", dryv.Property.tuple(Contact)), dryv.Property[tuple[Contact]]
    )
    assert_type(
        domain.property("Pair", dryv.Property.tuple(text, Contact)),
        dryv.Property[tuple[str, Contact]],
    )
    domain.property("Many", dryv.Property.tuple(Contact, text, Contact))
    assert {
        item.name
        for item in dryv.App("structured_properties").groups(domain).snapshot().declarations
    } == {
        "Text",
        "Contact",
        "Record",
        "Single",
        "Pair",
        "Many",
    }


def test_temporal_precision_is_required_for_points_in_time_only() -> None:
    for spec, message in (
        (dryv.Property.temporal.instant(), "instant temporal properties require precision"),
        (dryv.Property.temporal.date().precision("second"), "precision is not valid"),
    ):
        domain = dryv.Group("temporal")
        domain.property("Value", spec)
        with pytest.raises(dryv.AuthoringError, match=message):
            dryv.App("temporal").groups(domain).snapshot()
