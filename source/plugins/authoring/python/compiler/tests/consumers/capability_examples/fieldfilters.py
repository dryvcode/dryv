"""Explicit field-query capabilities, independent of stored-read predicate contracts."""

from enum import Enum

from dryv.author import dryv
from dryv.author.query import filter

domain = dryv.Group("fieldfilters")
Text = domain.property("Text", dryv.Property.string())
Count = domain.property("Count", dryv.Property.integer())
Date = domain.property("Date", dryv.Property.temporal.date())
Flag = domain.property("Flag", dryv.Property.boolean())


class Status(Enum):
    ACTIVE = "active"
    CLOSED = "closed"


State = domain.property("State", dryv.Property.enum(Status))
Rank = domain.property("Rank", dryv.Property.enum(Status).ordered())


@domain.schema("Selection")
class Selection(dryv.Schema):
    text = dryv.Field(Text).query(
        filter=(
            filter.EQUAL,
            filter.NOT_EQUAL,
            filter.IN,
            filter.NOT_IN,
            filter.CONTAINS,
            filter.PREFIX,
            filter.ENDS_WITH,
        ),
        sort=True,
        search=True,
    )
    count = dryv.Field(Count).query(
        filter=(
            filter.GREATER_THAN,
            filter.GREATER_THAN_OR_EQUAL,
            filter.LESS_THAN,
            filter.LESS_THAN_OR_EQUAL,
            filter.BETWEEN,
        ),
    )
    date = dryv.Field(Date).query(filter=(filter.BEFORE, filter.AFTER, filter.BETWEEN))
    maybe = (
        dryv.Field(Text)
        .optional()
        .nullable()
        .query(filter=(filter.IS_NULL, filter.IS_NOT_NULL, filter.EXISTS, filter.NOT_EXISTS))
    )
    values = (
        dryv.Field(Count)
        .array(min=1)
        .query(
            filter=(
                filter.CONTAINS,
                filter.CONTAINS_ANY,
                filter.CONTAINS_ALL,
                filter.IS_EMPTY,
                filter.IS_NOT_EMPTY,
            )
        )
    )
    state = dryv.Field(State).query(filter=(filter.EQUAL, filter.IN))
    rank = dryv.Field(Rank).query(filter=(filter.BEFORE, filter.AFTER), sort=True)
    active = dryv.Field(Flag).query(filter=(filter.EQUAL, filter.NOT_IN))


app = dryv.App("fieldfilters").groups(domain)
