"""Kinds of text, given by keyword: `Property.string(kind=kind.Email)`.

The class is enough; a kind that takes options is called with them."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True)
class StringKind:
    factory: ClassVar[str]


@dataclass(frozen=True)
class Uuid(StringKind):
    factory: ClassVar[str] = "uuid"


@dataclass(frozen=True)
class Email(StringKind):
    factory: ClassVar[str] = "email"


@dataclass(frozen=True)
class Url(StringKind):
    factory: ClassVar[str] = "url"


@dataclass(frozen=True)
class Uri(StringKind):
    factory: ClassVar[str] = "uri"


@dataclass(frozen=True)
class Slug(StringKind):
    factory: ClassVar[str] = "slug"


@dataclass(frozen=True)
class Hostname(StringKind):
    factory: ClassVar[str] = "hostname"


@dataclass(frozen=True)
class IpAddress(StringKind):
    factory: ClassVar[str] = "ip"


@dataclass(frozen=True)
class Ipv4(StringKind):
    factory: ClassVar[str] = "ipv4"


@dataclass(frozen=True)
class Ipv6(StringKind):
    factory: ClassVar[str] = "ipv6"


@dataclass(frozen=True)
class Ulid(StringKind):
    factory: ClassVar[str] = "ulid"


@dataclass(frozen=True)
class Base64(StringKind):
    factory: ClassVar[str] = "base64"


@dataclass(frozen=True)
class Hex(StringKind):
    factory: ClassVar[str] = "hex"


@dataclass(frozen=True)
class Jwt(StringKind):
    factory: ClassVar[str] = "jwt"


@dataclass(frozen=True)
class Html(StringKind):
    factory: ClassVar[str] = "html"


@dataclass(frozen=True)
class Markdown(StringKind):
    factory: ClassVar[str] = "markdown"


@dataclass(frozen=True)
class Json(StringKind):
    factory: ClassVar[str] = "json"


@dataclass(frozen=True)
class Yaml(StringKind):
    factory: ClassVar[str] = "yaml"


@dataclass(frozen=True)
class Xml(StringKind):
    factory: ClassVar[str] = "xml"


@dataclass(frozen=True)
class Csv(StringKind):
    factory: ClassVar[str] = "csv"


@dataclass(frozen=True)
class Phone(StringKind):
    factory: ClassVar[str] = "phone"


@dataclass(frozen=True)
class E164(StringKind):
    factory: ClassVar[str] = "e164"


@dataclass(frozen=True)
class Semver(StringKind):
    factory: ClassVar[str] = "semver"


@dataclass(frozen=True)
class Locale(StringKind):
    factory: ClassVar[str] = "locale"


@dataclass(frozen=True)
class Path(StringKind):
    factory: ClassVar[str] = "path"


@dataclass(frozen=True)
class Regex(StringKind):
    factory: ClassVar[str] = "regex"


@dataclass(frozen=True)
class NumberKind:
    """The representation of a number, given by keyword: `Property.number(kind=kind.Decimal, ...)`."""

    factory: ClassVar[str]


@dataclass(frozen=True)
class Integer(NumberKind):
    factory: ClassVar[str] = "integer"


@dataclass(frozen=True)
class Decimal(NumberKind):
    factory: ClassVar[str] = "decimal"


@dataclass(frozen=True)
class Money(NumberKind):
    factory: ClassVar[str] = "money"


@dataclass(frozen=True)
class Float(NumberKind):
    factory: ClassVar[str] = "float"


@dataclass(frozen=True)
class Double(NumberKind):
    factory: ClassVar[str] = "double"


@dataclass(frozen=True)
class TemporalKind:
    """The meaning of a date or time value: `Property.temporal(kind=kind.Instant, ...)`."""

    factory: ClassVar[str]


@dataclass(frozen=True)
class Date(TemporalKind):
    factory: ClassVar[str] = "date"


@dataclass(frozen=True)
class Time(TemporalKind):
    factory: ClassVar[str] = "time"


@dataclass(frozen=True)
class DateTime(TemporalKind):
    factory: ClassVar[str] = "datetime"


@dataclass(frozen=True)
class Instant(TemporalKind):
    factory: ClassVar[str] = "instant"


@dataclass(frozen=True)
class Zoned(TemporalKind):
    factory: ClassVar[str] = "zoned"


@dataclass(frozen=True)
class Duration(TemporalKind):
    factory: ClassVar[str] = "duration"


@dataclass(frozen=True)
class YearMonth(TemporalKind):
    factory: ClassVar[str] = "yearmonth"


@dataclass(frozen=True)
class MonthDay(TemporalKind):
    factory: ClassVar[str] = "monthday"
