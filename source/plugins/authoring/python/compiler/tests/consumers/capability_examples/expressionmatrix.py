"""Typed expressions construct contracts; they do not evaluate application behavior."""

from dryv.author import dryv
from dryv.author.context import Context, expression, slot
from dryv.author.schema import Field, Schema

rules = dryv.Group("expressionmatrix")
Number = rules.property("Number", dryv.Property.integer())
Text = rules.property("Text", dryv.Property.string())
Instant = rules.property("Instant", dryv.Property.temporal.instant().precision("millisecond"))
Zoned = rules.property("Zoned", dryv.Property.temporal.zoned().precision("millisecond"))


@rules.schema("Request")
class Request(Schema):
    amount = Field(Number)
    at = Field(Instant)
    point = Field.geometry(shape=dryv.GeometryKind.POINT, srid=4326)
    polygon = Field.geometry(shape=dryv.GeometryKind.POLYGON, srid=4326).nullable()


class Check(Context):
    request = slot(Request)
    limit = slot(Number)
    at = slot(Instant)
    zoned = slot(Zoned)


class Actor(Context):
    id = slot(Text)


Threshold = (
    rules.computation("Threshold", expression.value(10))
    .description("The configured limit")
    .tags("limits")
    .explain(dryv.Explanation.Kind.HINT, "An authored threshold")
)
Now = rules.computation("Now", expression.now())
Duration = rules.computation("Duration", expression.duration(days=1, hours=2, milliseconds=500))
CalendarDuration = rules.computation("CalendarDuration", expression.duration(years=1, months=2))
ClockDuration = rules.computation("ClockDuration", expression.duration(minutes=3, seconds=4))
Zone = rules.computation("Zone", expression.in_time_zone(expression.now(), "Africa/Nairobi"))
Date = rules.computation("Date", expression.date(expression.reference(Zone)))
Time = rules.computation("Time", expression.time(expression.reference(Zone)))
DateTime = rules.computation("DateTime", expression.date_time(expression.reference(Zone)))
Tomorrow = rules.computation(
    "Tomorrow", expression.add(expression.now(), expression.duration(days=1))
)
Yesterday = rules.computation(
    "Yesterday", expression.subtract(expression.reference(Date), expression.duration(days=1))
)
Utc = rules.computation("Utc", expression.instant(expression.reference(Zone)))
YearMonth = rules.computation("YearMonth", expression.year_month(expression.reference(Zone)))
ContextDate = rules.computation(
    "ContextDate",
    contexts=Check,
    output=rules.property("DateValue", dryv.Property.temporal.date()),
    build=lambda context: expression.date(context.field(Check.zoned)),
)

Equal = (
    rules.expression("Equal", expression.equal(expression.value(1), expression.value(1)))
    .description("Equal constants")
    .tags("rules")
)
Different = rules.expression(
    "Different", expression.not_equal(expression.value(1), expression.value(2))
)
Less = rules.expression("Less", expression.less_than(expression.value(1), expression.value(2)))
AtMost = rules.expression(
    "AtMost", expression.less_than_or_equal(expression.value(1), expression.value(2))
)
Greater = rules.expression(
    "Greater", expression.greater_than(expression.value(2), expression.value(1))
)
AtLeast = rules.expression(
    "AtLeast", expression.greater_than_or_equal(expression.value(2), expression.value(1))
)
All = rules.expression(
    "All", expression.all_of(expression.reference(Equal), expression.reference(Different))
)
Any = rules.expression(
    "Any", expression.any_of(expression.reference(Less), expression.reference(Greater))
)
Not = rules.expression("Not", expression.not_(expression.reference(Equal)))
Null = rules.computation("Null", expression.value(None))
Add = rules.computation(
    "Add", expression.add(expression.value(1), expression.value(2), expression.value(3))
)
Subtract = rules.computation(
    "Subtract", expression.subtract(expression.value(8), expression.value(2), expression.value(1))
)
Multiply = rules.computation(
    "Multiply", expression.multiply(expression.value(2), expression.value(3), expression.value(4))
)
Divide = rules.computation(
    "Divide", expression.divide(expression.value(12), expression.value(2), expression.value(3))
)
WithinLimit = rules.expression(
    "WithinLimit",
    contexts=Check,
    build=lambda context: expression.less_than_or_equal(
        context.field(Check.request).field(Request.amount), context.field(Check.limit)
    ),
)
Area = rules.computation("Area", expression.area(Request.polygon))
Centroid = rules.computation("Centroid", expression.centroid(Request.polygon))
Envelope = rules.computation("Envelope", expression.envelope(Request.point))

Authenticated = rules.policy("Authenticated", provides=Actor).role(dryv.PolicyRole.AUTHENTICATION)
Authorized = rules.policy("Authorized", requires=Check, provides=Actor, rule=WithinLimit).role(
    dryv.PolicyRole.AUTHORIZATION
)
Owned = rules.policy("Owned", rule=Equal).role(dryv.PolicyRole.OWNERSHIP)
Rate = rules.policy("Rate", requires=Check, rule=WithinLimit).role(dryv.PolicyRole.RATE)
Flag = rules.policy("Flag", rule=Equal).role(dryv.PolicyRole.FEATURE_FLAG)
ArrayLiteral = rules.computation("ArrayLiteral", expression.value([1, 2, 3]))
TupleLiteral = rules.computation("TupleLiteral", expression.value(("a", "b")))
ObjectLiteral = rules.computation("ObjectLiteral", expression.value({"enabled": True}))
NestedLiteral = rules.computation("NestedLiteral", expression.value({"values": [1, 2]}))
ContextDateCopy = rules.computation(
    "ContextDateCopy",
    contexts=Check,
    output=rules.property("CopiedDate", dryv.Property.temporal.date()),
    build=lambda context: expression.reference(ContextDate),
)

# Providing contexts and rules does not grant access or implement authorization.
app = dryv.App("expressionmatrix").groups(rules)
