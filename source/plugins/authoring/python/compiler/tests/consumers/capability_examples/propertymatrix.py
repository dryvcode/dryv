"""Public property authoring: individual formats and relative temporal rules.

This example establishes authorability. Compiler acceptance is a separate checklist pass.
"""

from enum import Enum

from dryv.author import dryv
from dryv.author.type import Parameter, Type

properties = dryv.Group("propertymatrix")

CountryCode = properties.property("CountryCode", dryv.Property.string.format("country-code"))
CurrencyCode = properties.property("CurrencyCode", dryv.Property.string.format("currency-code"))
LanguageTag = properties.property("LanguageTag", dryv.Property.string.format("language-tag"))
MimeType = properties.property("MimeType", dryv.Property.string.format("mime-type"))
HexColor = properties.property("HexColor", dryv.Property.string.format("hex-color"))
FilePath = properties.property("FilePath", dryv.Property.string.format("file-path"))
FileName = properties.property("FileName", dryv.Property.string.format("file-name"))
Uuid = properties.property("Uuid", dryv.Property.string.uuid())
Email = properties.property("Email", dryv.Property.string.email())
Url = properties.property("Url", dryv.Property.string.url())
Uri = properties.property("Uri", dryv.Property.string.uri())
Slug = properties.property("Slug", dryv.Property.string.slug())
Hostname = properties.property("Hostname", dryv.Property.string.hostname())
IpAddress = properties.property("IpAddress", dryv.Property.string.ip())
Ipv4 = properties.property("Ipv4", dryv.Property.string.ipv4())
Ipv6 = properties.property("Ipv6", dryv.Property.string.ipv6())
Ulid = properties.property("Ulid", dryv.Property.string.ulid())
Base64 = properties.property("Base64", dryv.Property.string.base64())
Hex = properties.property("Hex", dryv.Property.string.hex())
Jwt = properties.property("Jwt", dryv.Property.string.jwt())
Html = properties.property("Html", dryv.Property.string.html())
Markdown = properties.property("Markdown", dryv.Property.string.markdown())
Json = properties.property("Json", dryv.Property.string.json())
Yaml = properties.property("Yaml", dryv.Property.string.yaml())
Xml = properties.property("Xml", dryv.Property.string.xml())
Csv = properties.property("Csv", dryv.Property.string.csv())
Phone = properties.property("Phone", dryv.Property.string.phone())
E164 = properties.property("E164", dryv.Property.string.e164())
Semver = properties.property("Semver", dryv.Property.string.semver())
Locale = properties.property("Locale", dryv.Property.string.locale())
Path = properties.property("Path", dryv.Property.string.path())
Regex = properties.property("Regex", dryv.Property.string.regex())

Text = properties.property(
    "Text",
    dryv.Property.string()
    .length(min=2, max=40)
    .pattern(
        match=("^[a-z]+$",),
        starts=("a",),
        ends=("z",),
        allow=("a", "z"),
        deny=("x",),
    ),
)
Int8 = properties.property("Int8", dryv.Property.number.int8())
Int16 = properties.property("Int16", dryv.Property.number.int16())
Int32 = properties.property("Int32", dryv.Property.number.int32())
Int64 = properties.property("Int64", dryv.Property.number.int64())
Uint8 = properties.property("Uint8", dryv.Property.number.uint8())
Uint16 = properties.property("Uint16", dryv.Property.number.uint16())
Uint32 = properties.property("Uint32", dryv.Property.number.uint32())
Uint64 = properties.property("Uint64", dryv.Property.number.uint64())
Float = properties.property("Float", dryv.Property.number.float())
Double = properties.property("Double", dryv.Property.number.double())
Float32 = properties.property("Float32", dryv.Property.number.float32())
Float64 = properties.property("Float64", dryv.Property.number.float64())
Positive = properties.property("Positive", dryv.Property.number.positive())
Negative = properties.property("Negative", dryv.Property.number.negative())
Ratio = properties.property("Ratio", dryv.Property.number.ratio())
NonNegative = properties.property("NonNegative", dryv.Property.number.non_negative())
NonPositive = properties.property("NonPositive", dryv.Property.number.non_positive())
PositiveInteger = properties.property("PositiveInteger", dryv.Property.number.positive_integer())
NonNegativeInteger = properties.property(
    "NonNegativeInteger", dryv.Property.number.non_negative_integer()
)
NegativeInteger = properties.property("NegativeInteger", dryv.Property.number.negative_integer())
NonPositiveInteger = properties.property(
    "NonPositiveInteger", dryv.Property.number.non_positive_integer()
)
Percentage = properties.property("Percentage", dryv.Property.number.percentage())
Probability = properties.property("Probability", dryv.Property.number.probability())
Latitude = properties.property("Latitude", dryv.Property.number.latitude())
Longitude = properties.property("Longitude", dryv.Property.number.longitude())
Port = properties.property("Port", dryv.Property.number.port())
HttpStatus = properties.property("HttpStatus", dryv.Property.number.http_status())
Counter = properties.property("Counter", dryv.Property.number.counter())
Quantity = properties.property("Quantity", dryv.Property.number.quantity())
Rating = properties.property("Rating", dryv.Property.number.rating())
Score = properties.property("Score", dryv.Property.number.score())
Year = properties.property("Year", dryv.Property.number.year())
Month = properties.property("Month", dryv.Property.number.month())
Day = properties.property("Day", dryv.Property.number.day())
Hour = properties.property("Hour", dryv.Property.number.hour())
Minute = properties.property("Minute", dryv.Property.number.minute())
Second = properties.property("Second", dryv.Property.number.second())

PlainNumber = properties.property("PlainNumber", dryv.Property.number())
Integer = properties.property("Integer", dryv.Property.integer())
CustomInteger = properties.property(
    "CustomInteger", dryv.Property.number.integer(bits=32, unsigned=True)
)
Decimal = properties.property("Decimal", dryv.Property.number.decimal(precision=12, scale=3))
Bounded = properties.property(
    "Bounded", dryv.Property.number().range(min=0, max=10).multiple_of(0.5)
)
Formatted = properties.property("Formatted", dryv.Property.number.double().format("float64"))
MajorMoney = properties.property(
    "MajorMoney", dryv.Property.number.money(currency="KES", precision=12, scale=2)
)
MinorMoney = properties.property(
    "MinorMoney", dryv.Property.number.money(currency="KES", minor_units=True)
)
Boolean = properties.property("Boolean", dryv.Property.boolean())
TemporalDate = properties.property("TemporalDate", dryv.Property.temporal.date())
TemporalTime = properties.property("TemporalTime", dryv.Property.temporal.time())
TemporalDatetime = properties.property("TemporalDatetime", dryv.Property.temporal.datetime())
TemporalInstant = properties.property(
    "TemporalInstant", dryv.Property.temporal.instant().precision("millisecond")
)
TemporalZoned = properties.property(
    "TemporalZoned", dryv.Property.temporal.zoned().precision("millisecond")
)
TemporalDuration = properties.property("TemporalDuration", dryv.Property.temporal.duration())
TemporalYearmonth = properties.property("TemporalYearmonth", dryv.Property.temporal.yearmonth())
TemporalMonthday = properties.property("TemporalMonthday", dryv.Property.temporal.monthday())

Interval = properties.property("Interval", dryv.Property.temporal.interval(TemporalInstant))
BoundedDate = properties.property(
    "BoundedDate", dryv.Property.temporal.date().between(min="2020-01-01", max="2030-01-01")
)
DateLimit = properties.computation(
    "DateLimit", dryv.expression.date(dryv.expression.in_time_zone(dryv.expression.now(), "UTC"))
)
ReferencedDate = properties.property(
    "ReferencedDate", dryv.Property.temporal.date().between(min=DateLimit)
)
Recent = properties.property(
    "Recent",
    dryv.Property.temporal.instant()
    .precision("millisecond")
    .past(dryv.Property.temporal.offset(days=7)),
)
Soon = properties.property(
    "Soon",
    dryv.Property.temporal.instant()
    .precision("millisecond")
    .future(dryv.Property.temporal.offset(hours=2, seconds=0.5)),
)
Past = properties.property("Past", dryv.Property.temporal.instant().precision("millisecond").past())
Future = properties.property(
    "Future", dryv.Property.temporal.instant().precision("millisecond").future()
)
Zoned = properties.property(
    "Zoned", dryv.Property.temporal.zoned().precision("millisecond").zone("Africa/Nairobi")
)
SecondPrecision = properties.property(
    "SecondPrecision", dryv.Property.temporal.instant().precision("second")
)
Milli = properties.property(
    "MilliPrecision", dryv.Property.temporal.instant().precision("millisecond")
)
Micro = properties.property(
    "MicroPrecision", dryv.Property.temporal.instant().precision("microsecond")
)

LiteralText = properties.property("LiteralText", dryv.Property.literal("ready"))
LiteralInteger = properties.property("LiteralInteger", dryv.Property.literal(7))
LiteralNumber = properties.property("LiteralNumber", dryv.Property.literal(0.5))
LiteralBoolean = properties.property("LiteralBoolean", dryv.Property.literal(True))
LiteralNull = properties.property("LiteralNull", dryv.Property.literal(None))


class Status(Enum):
    open = "open"
    closed = "closed"


class Rank(Enum):
    low = 1
    high = 2


StatusValue = properties.property(
    "Status",
    dryv.Property.enum(
        Status,
        members=(dryv.Member(Status.open, title="Open", description="Accepts edits"),),
    ).ordered(),
)
RankValue = properties.property("Rank", dryv.Property.enum(Rank))


class Address(dryv.Composite):
    street = dryv.Field(Text)
    unit = dryv.Field(Integer).optional().nullable()
    labels = dryv.Field(Text).array(min=1, max=5)


AddressValue = properties.property("Address", dryv.Property.composite(Address))


@properties.schema("Contact")
class Contact(dryv.Schema):
    name = dryv.Field(Text)


SchemaTuple = properties.property("SchemaTuple", dryv.Property.tuple(Contact))
MixedTuple = properties.property("MixedTuple", dryv.Property.tuple(Text, Contact))
MixedMany = properties.property("MixedMany", dryv.Property.tuple(Text, Contact, Boolean))
SchemaRecord = properties.property("SchemaRecord", dryv.Property.record(Text, Contact))
Record = properties.property("Record", dryv.Property.record(Text, Integer))
TupleOne = properties.property("TupleOne", dryv.Property.tuple(Text))
TupleTwo = properties.property("TupleTwo", dryv.Property.tuple(Text, Integer))
TupleMany = properties.property(
    "TupleMany", dryv.Property.tuple(Text, Integer, Boolean, AddressValue)
)
Item = Parameter("Item", "A value inside a container")
Envelope = properties.generic(
    "Envelope",
    parameters=(Item,),
    body=Type.object(
        {
            "value": Type.parameter(Item),
            "history": Type.parameter(Item).nullable().array(min=1, max=3),
            "labels": Type.record(Type.ref(Text), Type.ref(Integer)),
        },
        optional=("history",),
    ),
)
Applied = properties.property("Applied", Envelope.apply(Type.ref(AddressValue)))
Alternatives = properties.generic(
    "Alternatives",
    parameters=(Item,),
    body=Type.union(Type.parameter(Item), Type.literal(None), Type.ref(Boolean), Type.ref(Integer)),
)
AlternativeText = properties.property("AlternativeText", Alternatives.apply(Type.ref(Text)))
TupleContainer = properties.generic(
    "TupleContainer",
    parameters=(Item,),
    body=Type.tuple(Type.parameter(Item), Type.ref(Integer), Type.literal("last")),
)
TupleApplication = properties.property("TupleApplication", TupleContainer.apply(Type.ref(Text)))

Annotated = properties.property(
    "Annotated",
    dryv.Property.string()
    .description("An authored label")
    .examples("alpha", "beta")
    .tags("public")
    .notes(dryv.Note.Kind.ADVICE, "Use a concise label"),
)
Deprecated = properties.property(
    "Deprecated",
    dryv.Property.string().deprecated(since="1.0", reason="Use Text", replaced_by=Text),
)
Removed = properties.property(
    "Removed",
    dryv.Property.string().removed(since="1.0", reason="Use Text", replaced_by=Text),
)

Allowed = properties.expression("Allowed", dryv.expression.value(True))
ValidatedAddress = properties.property(
    "ValidatedAddress",
    dryv.Property.composite(Address, invariants=(Allowed,)),
)

app = dryv.App("propertymatrix").groups(properties)
