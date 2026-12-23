"""One-call number, temporal, file and enum properties; shared rules and identity (P01-P04, B20)."""

from enum import Enum
from typing import Any, cast

import pytest

from dryv.author import PDF, AuthoringError, dryv, kind, megabytes
from dryv.author.modules.foundation.values import NumberSpec, StringSpec
from dryv.author.rules import Length, Pattern, Range, Size

Property = dryv.Property
SINGLE_LINE = Pattern(deny=("\n", "\r", "\x00"))


def states(group: dryv.Group) -> dict[str, Any]:
    return {item.name: item.state for item in dryv.App("v3").groups(group).snapshot().declarations}


def group_with(name: str, spec: Any) -> Any:
    group = dryv.Group(f"one_{name.lower()}")
    group.property(name, spec)
    return states(group)[name]


class Priority(Enum):
    LOW = "low"
    HIGH = "high"


def test_numbers_in_one_call_carry_their_own_units() -> None:
    group = dryv.Group("numbers")
    group.property("Age", Property.number(kind=kind.Integer, range=Range(min=0)))
    group.property("Price", Property.number(kind=kind.Decimal, precision=12, scale=2))
    group.property("Cents", Property.number(kind=kind.Money, currency="KES", minor_units=True))
    group.property(
        "Amount", Property.number(kind=kind.Money, currency="USD", precision=12, scale=2)
    )
    found = states(group)
    assert found["Age"].range.min == 0 and found["Age"].kind == "integer"
    assert (found["Price"].precision, found["Price"].scale) == (12, 2)
    assert found["Cents"].minor_units is True and found["Cents"].currency == "KES"
    assert found["Amount"].currency == "USD" and found["Amount"].scale == 2


@pytest.mark.parametrize(
    "build",
    [
        lambda: Property.number(kind=kind.Money, minor_units=True, precision=2, scale=1),
        lambda: Property.number(kind=kind.Money, currency="KES"),
        lambda: Property.number(kind=kind.Integer, scale=2),
        lambda: Property.number(kind=kind.Decimal, precision=5),
        lambda: Property.number(kind=kind.Decimal, precision=5, scale=1, currency="KES"),
        lambda: Property.number(kind=cast(Any, kind.Date)),
        lambda: Property.string(kind=cast(Any, kind.Integer)),
    ],
)
def test_conflicting_or_foreign_number_options_are_rejected(build: Any) -> None:
    with pytest.raises(AuthoringError):
        build()


def test_temporal_values_in_one_call_distinguish_dates_instants_and_durations() -> None:
    group = dryv.Group("time")
    group.property("Birthday", Property.temporal(kind=kind.Date, past=True))
    group.property("Timeout", Property.temporal(kind=kind.Duration))
    group.property("CreatedAt", Property.temporal(kind=kind.Instant, precision="millisecond"))
    group.property(
        "Opens",
        Property.temporal(kind=kind.Zoned, precision="second", zone="Africa/Nairobi", future=True),
    )
    found = states(group)
    assert (found["Birthday"].kind, found["Birthday"].past) == ("date", True)
    assert found["Timeout"].kind == "duration" and found["Timeout"].precision is None
    assert (found["CreatedAt"].kind, found["CreatedAt"].precision) == ("instant", "millisecond")
    assert found["Opens"].time_zone == "Africa/Nairobi" and found["Opens"].future is True


@pytest.mark.parametrize(
    "build",
    [
        lambda: Property.temporal(kind=kind.Date, precision="second"),
        lambda: Property.temporal(kind=kind.Duration, past=True),
        lambda: Property.temporal(kind=kind.Instant, past=True, future=True),
        lambda: Property.temporal(kind=kind.Date, zone="UTC"),
        lambda: Property.temporal(kind=cast(Any, kind.Integer)),
    ],
)
def test_incompatible_temporal_options_are_rejected(build: Any) -> None:
    with pytest.raises(AuthoringError):
        build()


def test_file_limits_media_and_size_in_one_call_equal_the_chained_form() -> None:
    group = dryv.Group("files")
    group.property("Contract", Property.file(kinds=(PDF,), size=Size(max=megabytes(10))))
    group.property("Chained", Property.file(*PDF).size(max=10_000_000))
    found = states(group)
    assert found["Contract"].media_types == ("application/pdf",)
    assert found["Contract"].max_bytes == 10_000_000
    for part in ("media_types", "max_bytes", "type"):
        assert getattr(found["Contract"], part) == getattr(found["Chained"], part)
    with pytest.raises(AuthoringError):
        Property.file(kinds=(PDF,), size=Size())


def test_enum_order_is_declared_with_the_enum() -> None:
    group = dryv.Group("enums")
    group.property("Priority", Property.enum(Priority, ordered=True))
    group.property("Colour", Property.enum(Priority))
    found = states(group)
    assert found["Priority"].ordered is True and not found["Colour"].ordered
    assert list(found["Priority"].values) == ["LOW", "HIGH"]
    assert found["Priority"].values["HIGH"].value == "high"


def test_standalone_values_keep_identity_and_independent_rules() -> None:
    group = dryv.Group("identity")
    title_value = group.property(
        "Title",
        Property.string(length=Length(min=1, max=80), pattern=SINGLE_LINE, description="A title."),
    )
    group.property("Label", Property.string(length=Length(min=1, max=40), pattern=SINGLE_LINE))
    flag = group.property("Flag", Property.boolean())
    toggle = group.property("Toggle", Property.boolean())

    @group.schema
    class Project(dryv.Schema):
        title = dryv.Field(title_value)
        has_more = dryv.Field(flag)
        show_hidden = dryv.Field(toggle).default(False)

    @group.schema
    class Task(dryv.Schema):
        title = dryv.Field(title_value)

    found = states(group)
    assert found["Title"].description == "A title."
    assert found["Title"].length.max == 80 and found["Label"].length.max == 40
    assert found["Flag"].type == found["Toggle"].type == "boolean"
    assert found["Flag"] is not found["Toggle"]
    assert found["Project"].fields["title"].ref == found["Task"].fields["title"].ref
    assert found["Project"].fields["show_hidden"].default is False
    assert found["Project"].fields["has_more"].default_present is False


def test_family_binding_before_and_inline_produce_the_same_identities() -> None:
    def build_inline() -> dict[str, Any]:
        group = dryv.Group("family")
        name: StringSpec

        @group.property(name := Property.string(length=Length(min=1, max=150), pattern=SINGLE_LINE))
        class Name:
            short = name(length=Length(max=40))

        return states(group)

    def build_bound() -> dict[str, Any]:
        group = dryv.Group("family")
        name = Property.string(length=Length(min=1, max=150), pattern=SINGLE_LINE)

        @group.property(name)
        class Name:
            short = name(length=Length(max=40))

        return states(group)

    inline, bound = build_inline(), build_bound()
    assert set(inline) == set(bound) == {"Name", "Name.short"}
    for key in inline:
        assert inline[key].length == bound[key].length
        assert inline[key].pattern == bound[key].pattern
    assert inline["Name.short"].length.min == 1 and inline["Name.short"].length.max == 40


def test_family_members_inherit_lower_bounds_and_replace_the_maximum() -> None:
    group = dryv.Group("text")
    text = Property.string(length=Length(min=1), pattern=Pattern(match=(r"^[^\x00]*$",)))

    @group.property(text)
    class Text:
        short = text(length=Length(max=160))
        long = text(length=Length(max=10_000))

    found = states(group)
    assert (found["Text.short"].length.min, found["Text.short"].length.max) == (1, 160)
    assert (found["Text.long"].length.min, found["Text.long"].length.max) == (1, 10_000)
    assert found["Text.short"].pattern == found["Text"].pattern


def test_merged_rules_keep_omitted_parts_and_reject_contradictions() -> None:
    base = Property.string(length=Length(min=2, max=10), pattern=Pattern(match=("a",), deny=("b",)))
    merged = base(length=Length(max=5), pattern=Pattern(deny=("c",)))
    group = dryv.Group("merge")
    group.property("Base", base)
    group.property("Merged", merged)
    found = states(group)
    assert (found["Merged"].length.min, found["Merged"].length.max) == (2, 5)
    assert found["Merged"].pattern.match == found["Base"].pattern.match
    assert found["Merged"].pattern.deny == ("c",)  # a tuple replaces, it does not append
    with pytest.raises(AuthoringError):
        base(length=Length(min=20))
    zero = group_with("Zero", Property.string(length=Length(min=0, max=0)))
    assert (zero.length.min, zero.length.max) == (0, 0)


def test_formatted_text_keeps_source_text_and_whitespace_kinds() -> None:
    group = dryv.Group("formatted")
    for name, text_kind in (("Json", kind.Json), ("Xml", kind.Xml), ("Yaml", kind.Yaml)):
        group.property(name, Property.string(kind=text_kind))
    found = states(group)
    assert [found[key].format for key in ("Json", "Xml", "Yaml")] == ["json", "xml", "yaml"]
    assert all(found[key].length is None and found[key].normalization is None for key in found)


def test_a_variant_from_an_unrelated_base_is_rejected() -> None:
    group = dryv.Group("unrelated")
    other = Property.string(length=Length(max=5))
    with pytest.raises(AuthoringError):

        @group.property(Property.string(length=Length(min=1)))
        class Name:
            short = other(length=Length(max=3))

    assert "Name" not in states(group)


def test_a_later_variant_may_derive_from_an_earlier_one_without_changing_it() -> None:
    group = dryv.Group("chain")

    integer: NumberSpec[int]

    @group.property(integer := Property.integer())
    class Integer:
        nonnegative = integer(range=Range(min=0))
        positive = nonnegative(range=Range(min=1))

    found = states(group)
    assert found["Integer.nonnegative"].range.min == 0
    assert found["Integer.positive"].range.min == 1
    assert found["Integer"].range is None


def test_literals_enums_tuples_records_and_unions_register_as_distinct_identities() -> None:
    group = dryv.Group("families")
    text = group.property("Text", Property.string())
    group.property("Version", Property.literal("v1"))
    group.property("Nothing", Property.literal(None))
    group.property("Priority", Property.enum(Priority))
    group.property("Pair", Property.tuple(text, text))
    group.property("Index", Property.record(text, text))
    found = states(group)
    assert {"Version", "Nothing", "Priority", "Pair", "Index"} <= set(found)
    assert found["Version"].value == "v1" and found["Nothing"].value is None


def test_derived_family_has_its_own_lineage() -> None:
    group = dryv.Group("measurements")
    whole = Property.number(kind=kind.Integer)
    positive = whole(range=Range(min=1))

    @group.property(positive)
    class Height:
        small = positive(range=Range(max=10))
        narrow = small(range=Range(max=5))

    values = states(group)
    assert values["Height"].range.min == 1
    assert values["Height.small"].range.max == 10
    assert values["Height.narrow"].range.min == 1
    assert values["Height.narrow"].range.max == 5
    with pytest.raises(AuthoringError, match="class's rule"):

        @group.property(whole(range=Range(min=3)))
        class Wrong:
            sibling = whole(range=Range(max=1))

    assert set(states(group)) == set(values)


def test_address_is_one_string_format() -> None:
    group = dryv.Group("network")
    group.property("Endpoint", Property.string(kind=kind.IpAddress))
    assert states(group)["Endpoint"].format == "ip"
