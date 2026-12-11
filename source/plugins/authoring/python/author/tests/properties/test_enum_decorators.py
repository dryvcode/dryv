"""Enum decorators preserve Python class identity and owned property meaning."""

from enum import IntEnum, StrEnum
from typing import assert_type

import pytest

from dryv.author import dryv
from dryv.author.property import Property
from dryv.author.schema import Field, Schema


def test_enum_class_fields_and_existing_registration_forms() -> None:
    group = dryv.Group("reviews")
    feature = group.feature("Moderation")

    class Status(StrEnum):
        pending = "pending"
        approved = "approved"

    registered = feature.property("Status", Property.enum)(Status)
    assert registered is Status
    assert_type(registered, type[Status])

    @group.property("Rank", Property.enum)
    class Rank(IntEnum):
        low = 1
        high = 2

    @group.schema("Review")
    class Review(Schema):
        status = Field(Status).default(Status.pending)
        prior = dryv.field(Status).nullable().optional()
        ranks = Field(Rank).array()

    assert_type(Review.status, Field[Status])
    assert_type(Review.prior, Field[Status | None])
    assert_type(Review.ranks, Field[list[Rank]])
    app = dryv.App("reviews").groups(group)
    assert app.snapshot() == app.snapshot()
    assert app.snapshot().declarations
    # Direct registration and families remain independent choices.
    group.property("Text", Property.string())

    @group.property("Name")
    class Name(Property[str]):
        base = Property.string().length(min=1)

    assert_type(Field(Name), Field[str])


def test_unregistered_enum_and_reused_class_fail_clearly() -> None:
    class Status(StrEnum):
        ready = "ready"

    with pytest.raises(dryv.AuthoringError, match="registered"):
        Field(Status)
    first, second = dryv.Group("first"), dryv.Group("second")
    first.property("Status", Property.enum)(Status)
    with pytest.raises(dryv.AuthoringError, match="already registered"):
        second.property("Status", Property.enum)(Status)
    assert not second.raw.entries()


def test_failed_duplicate_registration_does_not_bind_enum_class() -> None:
    group = dryv.Group("reviews")

    class Existing(StrEnum):
        old = "old"

    group.property("Status", Property.enum(Existing))

    class Status(StrEnum):
        ready = "ready"

    with pytest.raises(ValueError, match="duplicate"):
        group.property("Status", Property.enum)(Status)
    with pytest.raises(dryv.AuthoringError, match="registered"):
        Field(Status)
    group.property("OtherStatus", Property.enum)(Status)
    assert dryv.App("recovered").groups(group).snapshot()


def test_decorator_rejects_non_enum_classes_and_unapproved_builders() -> None:
    from typing import cast

    from dryv.author.modules.foundation.values import E, EnumSpec

    group = dryv.Group("invalid")
    with pytest.raises(dryv.AuthoringError, match="Enum subclass"):
        group.property("Wrong", Property.enum)(cast(type[StrEnum], str))

    def wrapper(value: type[E]) -> EnumSpec[E]:
        return Property.enum(value)

    with pytest.raises(dryv.AuthoringError, match=r"Only Property\.enum"):
        group.property("Wrong", wrapper)
    assert not group.raw.entries()
