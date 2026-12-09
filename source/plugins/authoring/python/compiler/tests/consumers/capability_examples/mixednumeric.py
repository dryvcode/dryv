"""Integer precision and mixed numeric expression operands, with no coercion nodes."""

from dryv.author import dryv

numbers = dryv.Group("mixednumeric")
integer = dryv.expression.value(1)
decimal = dryv.expression.value(2.5)
Integer = numbers.computation("Integer", dryv.expression.add(integer, integer))
Floating = numbers.computation("Floating", dryv.expression.add(decimal, decimal))
Mixed = numbers.computation("Mixed", dryv.expression.add(integer, decimal))
Reversed = numbers.computation("Reversed", dryv.expression.add(decimal, integer))
LateFloat = numbers.computation(
    "LateFloat", dryv.expression.add(integer, integer, integer, decimal)
)
ReusedLate = numbers.computation(
    "ReusedLate", dryv.expression.add(dryv.expression.reference(LateFloat), integer)
)
Subtract = numbers.computation("Subtract", dryv.expression.subtract(decimal, integer, integer))
Multiply = numbers.computation("Multiply", dryv.expression.multiply(integer, decimal, integer))
Divide = numbers.computation("Divide", dryv.expression.divide(integer, decimal, integer))
Equal = numbers.expression("Equal", dryv.expression.equal(integer, decimal))
Different = numbers.expression("Different", dryv.expression.not_equal(integer, decimal))
Less = numbers.expression("Less", dryv.expression.less_than(integer, decimal))
AtMost = numbers.expression("AtMost", dryv.expression.less_than_or_equal(integer, decimal))
Greater = numbers.expression("Greater", dryv.expression.greater_than(integer, decimal))
AtLeast = numbers.expression("AtLeast", dryv.expression.greater_than_or_equal(integer, decimal))
Text = numbers.property("Text", dryv.Property.string())


@numbers.schema("Request")
class Request(dryv.Schema):
    label = dryv.Field(Text).nullable()


class Check(dryv.Context):
    request = dryv.slot(Request)


Missing = numbers.expression(
    "Missing",
    contexts=Check,
    build=lambda env: dryv.expression.equal(
        env.field(Check.request).field(Request.label), dryv.expression.value(None)
    ),
)
Present = numbers.expression(
    "Present",
    contexts=Check,
    build=lambda env: dryv.expression.not_equal(
        dryv.expression.value(None), env.field(Check.request).field(Request.label)
    ),
)
Named = numbers.expression(
    "Named",
    contexts=Check,
    build=lambda env: dryv.expression.equal(
        env.field(Check.request).field(Request.label), dryv.expression.value("Ada")
    ),
)
app = dryv.App("mixednumeric").groups(numbers)
