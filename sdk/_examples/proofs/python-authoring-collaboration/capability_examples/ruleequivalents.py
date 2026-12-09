"""Fluent rule conveniences expressed as explicit, typed canonical conditions."""

from dryv.author import dryv
from dryv.author.context import Environment, expression

domain = dryv.Group("ruleequivalents")
Text = domain.property("Text", dryv.Property.string())
Number = domain.property("Number", dryv.Property.integer())


@domain.schema("Choice")
class Choice(dryv.Schema):
    first = dryv.Field(Text).nullable()
    second = dryv.Field(Text).nullable()
    third = dryv.Field(Text).nullable()
    state = dryv.Field(Text)
    amount = dryv.Field(Number)
    start = dryv.Field(Number).nullable()
    end = dryv.Field(Number).nullable()

    @classmethod
    def invariants(cls) -> tuple[dryv.Invariant, ...]:
        return (dryv.Invariant("OneContact", ExactlyOne),)


class Check(dryv.Context):
    value = dryv.slot(Choice)


def contacts(context: Environment[Check]) -> tuple[dryv.Expr[str | None], ...]:
    value = context.field(Check.value)
    return tuple(value.field(field) for field in (Choice.first, Choice.second, Choice.third))


def all_or_none(context: Environment[Check]) -> dryv.Expr[bool]:
    values = contacts(context)
    return expression.any_of(
        expression.all_of(*(expression.equal(item, expression.value(None)) for item in values)),
        expression.all_of(*(expression.not_equal(item, expression.value(None)) for item in values)),
    )


def exactly_one(context: Environment[Check]) -> dryv.Expr[bool]:
    values = contacts(context)
    return expression.any_of(
        *(
            expression.all_of(
                *(
                    expression.not_equal(item, expression.value(None))
                    if index == chosen
                    else expression.equal(item, expression.value(None))
                    for index, item in enumerate(values)
                )
            )
            for chosen in range(len(values))
        )
    )


def at_most_one(context: Environment[Check]) -> dryv.Expr[bool]:
    return expression.any_of(
        expression.all_of(
            *(expression.equal(item, expression.value(None)) for item in contacts(context))
        ),
        exactly_one(context),
    )


def at_least_one(context: Environment[Check]) -> dryv.Expr[bool]:
    return expression.any_of(
        *(expression.not_equal(item, expression.value(None)) for item in contacts(context))
    )


def ordered(context: Environment[Check]) -> dryv.Expr[bool]:
    value = context.field(Check.value)
    start, end = value.field(Choice.start), value.field(Choice.end)
    return expression.any_of(
        expression.equal(start, expression.value(None)),
        expression.equal(end, expression.value(None)),
        expression.less_than(start, end),
    )


def membership(context: Environment[Check]) -> dryv.Expr[bool]:
    state = context.field(Check.value).field(Choice.state)
    # A non-empty, explicit choice set; no new membership node or convenience alias.
    return expression.any_of(
        *(expression.equal(state, expression.value(item)) for item in ("draft", "published"))
    )


def between(context: Environment[Check]) -> dryv.Expr[bool]:
    amount = context.field(Check.value).field(Choice.amount)
    return expression.all_of(
        expression.greater_than_or_equal(amount, expression.value(1)),
        expression.less_than_or_equal(amount, expression.value(10)),
    )


AllOrNone = domain.expression("AllOrNone", contexts=Check, build=all_or_none)
ExactlyOne = domain.expression("ExactlyOne", contexts=Check, build=exactly_one)
AtMostOne = domain.expression("AtMostOne", contexts=Check, build=at_most_one)
AtLeastOne = domain.expression("AtLeastOne", contexts=Check, build=at_least_one)
Ordered = domain.expression("Ordered", contexts=Check, build=ordered)
Membership = domain.expression("Membership", contexts=Check, build=membership)
NotMember = domain.expression(
    "NotMember", contexts=Check, build=lambda context: expression.not_(membership(context))
)
Between = domain.expression("Between", contexts=Check, build=between)
Implies = domain.expression(
    "Implies",
    contexts=Check,
    build=lambda context: expression.any_of(expression.not_(membership(context)), between(context)),
)
Differs = domain.expression(
    "Differs",
    contexts=Check,
    build=lambda context: expression.not_equal(
        context.field(Check.value).field(Choice.first),
        context.field(Check.value).field(Choice.second),
    ),
)
app = dryv.App("ruleequivalents").groups(domain)
