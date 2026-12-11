"""Explicit composite requirements make an invariant reusable without hidden schemas."""

from dryv.author import dryv

domain = dryv.Group("invariant_shape")
Count = domain.property("Count", dryv.Property.integer())
Text = domain.property("Text", dryv.Property.string())


class Quantity(dryv.Composite):
    quantity = dryv.Field(Count)


QuantityValue = domain.property("Quantity", dryv.Property.composite(Quantity))


class Check(dryv.Context):
    value = dryv.slot(QuantityValue)


Positive = domain.expression(
    "QuantityPositive",
    contexts=Check,
    build=lambda context: dryv.expression.greater_than(
        context.field(Check.value).field(Quantity.quantity), dryv.expression.value(0)
    ),
)


@domain.schema("CartItem")
class CartItem(dryv.Schema):
    quantity = dryv.Field(Count)
    label = dryv.Field(Text)

    @classmethod
    def invariants(cls) -> tuple[dryv.Invariant, ...]:
        return (dryv.Invariant("positive", Positive),)


@domain.schema("Request")
class Request(dryv.Schema):
    quantity = dryv.Field(Count)

    @classmethod
    def invariants(cls) -> tuple[dryv.Invariant, ...]:
        return (dryv.Invariant("positive", Positive),)


app = dryv.App("invariant_shape").groups(domain)
