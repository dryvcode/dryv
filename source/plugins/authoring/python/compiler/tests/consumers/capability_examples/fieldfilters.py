"""Explicit field-query capabilities, independent of stored-read predicate contracts."""

from enum import Enum

from dryv.author import dryv, find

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
    text = dryv.Field(Text).find(
        filter=(
            find.EQUAL,
            find.NOT_EQUAL,
            find.IN,
            find.NOT_IN,
            find.CONTAINS,
            find.PREFIX,
            find.ENDS_WITH,
        ),
        sort=True,
        search=True,
    )
    count = dryv.Field(Count).find(
        filter=(
            find.GREATER_THAN,
            find.GREATER_THAN_OR_EQUAL,
            find.LESS_THAN,
            find.LESS_THAN_OR_EQUAL,
            find.BETWEEN,
        ),
    )
    date = dryv.Field(Date).find(filter=(find.BEFORE, find.AFTER, find.BETWEEN))
    maybe = (
        dryv.Field(Text)
        .optional()
        .nullable()
        .find(filter=(find.IS_NULL, find.IS_NOT_NULL, find.EXISTS, find.NOT_EXISTS))
    )
    values = (
        dryv.Field(Count)
        .array(min=1)
        .find(
            filter=(
                find.CONTAINS,
                find.CONTAINS_ANY,
                find.CONTAINS_ALL,
                find.IS_EMPTY,
                find.IS_NOT_EMPTY,
            )
        )
    )
    state = dryv.Field(State).find(filter=(find.EQUAL, find.IN))
    rank = dryv.Field(Rank).find(filter=(find.BEFORE, find.AFTER), sort=True)
    active = dryv.Field(Flag).find(filter=(find.EQUAL, find.NOT_IN))


app = dryv.App("fieldfilters").groups(domain)
