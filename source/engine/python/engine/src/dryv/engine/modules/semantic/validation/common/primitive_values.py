from __future__ import annotations

import base64
import binascii
import ipaddress
import json
import math
import re
import uuid
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse
from xml.etree import ElementTree

from dryv.engine.contracts.semantic import (
    BooleanProperty,
    CanonicalValue,
    LengthConstraint,
    NumberProperty,
    PrimitiveProperty,
    StringProperty,
)
from dryv.engine.contracts.semantic.definitions.properties import FileProperty, JsonProperty

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_HOSTNAME = re.compile(
    r"^(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)"
    r"(?:\.(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?))*$"
)
_ULID = re.compile(r"^[0-9A-HJKMNP-TV-Z]{26}$")
_HEX = re.compile(r"^(?:[0-9A-Fa-f]{2})+$")
_JWT = re.compile(r"^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$")
_E164 = re.compile(r"^\+[1-9][0-9]{1,14}$")
_SEMVER = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)
_MIME = re.compile(r"^[A-Za-z0-9!#$&^_.+-]+/[A-Za-z0-9!#$&^_.+-]+$")
_LANGUAGE_TAG = re.compile(r"^[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*$")
_COUNTRY_CODE = re.compile(r"^[A-Z]{2}$")
_CURRENCY_CODE = re.compile(r"^[A-Z]{3}$")
_HEX_COLOR = re.compile(r"^#(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{4}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})$")


def _length_matches(constraint: LengthConstraint | None, size: int) -> bool:
    if constraint is None:
        return True
    if constraint.exact is not None:
        return size == constraint.exact
    if constraint.min is not None and size < constraint.min:
        return False
    return constraint.max is None or size <= constraint.max


def _patterns_match(prop: StringProperty, native: str) -> bool:
    constraint = prop.pattern
    if constraint is None:
        return True
    try:
        if constraint.match is not None and not all(
            re.search(pattern, native) is not None for pattern in constraint.match
        ):
            return False
        if constraint.starts is not None and not any(
            native.startswith(value) for value in constraint.starts
        ):
            return False
        if constraint.ends is not None and not any(
            native.endswith(value) for value in constraint.ends
        ):
            return False
        if constraint.allow is not None and not any(
            re.search(pattern, native) is not None for pattern in constraint.allow
        ):
            return False
        if constraint.deny is not None and any(
            re.search(pattern, native) is not None for pattern in constraint.deny
        ):
            return False
    except re.error:
        return False
    return True


def _string_format_matches(format_name: str, native: str) -> bool:
    if format_name == "email":
        return _EMAIL.fullmatch(native) is not None
    if format_name == "url":
        parsed = urlparse(native)
        return bool(parsed.scheme and parsed.netloc)
    if format_name == "uri":
        return bool(urlparse(native).scheme)
    if format_name == "slug":
        return _SLUG.fullmatch(native) is not None
    if format_name == "hostname":
        return _HOSTNAME.fullmatch(native) is not None
    if format_name in {"ip", "ipv4", "ipv6"}:
        if format_name == "ip" and "%" in native:
            return False
        try:
            address = ipaddress.ip_address(native)
        except ValueError:
            return False
        return format_name == "ip" or address.version == (4 if format_name == "ipv4" else 6)
    if format_name == "uuid":
        try:
            return str(uuid.UUID(native)) == native.lower()
        except ValueError:
            return False
    if format_name == "ulid":
        return _ULID.fullmatch(native) is not None
    if format_name == "base64":
        try:
            base64.b64decode(native, validate=True)
            return True
        except (ValueError, binascii.Error):
            return False
    if format_name == "hex":
        return _HEX.fullmatch(native) is not None
    if format_name == "jwt":
        return _JWT.fullmatch(native) is not None
    if format_name == "json":
        try:
            json.loads(native)
            return True
        except json.JSONDecodeError:
            return False
    if format_name == "xml":
        try:
            ElementTree.fromstring(native)
            return True
        except ElementTree.ParseError:
            return False
    if format_name == "e164":
        return _E164.fullmatch(native) is not None
    if format_name == "semver":
        return _SEMVER.fullmatch(native) is not None
    if format_name == "mime-type":
        return _MIME.fullmatch(native) is not None
    if format_name in {"locale", "language-tag"}:
        return _LANGUAGE_TAG.fullmatch(native) is not None
    if format_name == "country-code":
        return _COUNTRY_CODE.fullmatch(native) is not None
    if format_name == "currency-code":
        return _CURRENCY_CODE.fullmatch(native) is not None
    if format_name == "regex":
        try:
            re.compile(native)
            return True
        except re.error:
            return False
    if format_name == "hex-color":
        return _HEX_COLOR.fullmatch(native) is not None
    if format_name == "file-name":
        return native not in {"", ".", ".."} and "/" not in native and "\\" not in native
    if format_name in {
        "html",
        "markdown",
        "yaml",
        "csv",
        "phone",
        "path",
        "file-path",
    }:
        return True
    return True


def _decimal_shape_matches(prop: NumberProperty, native: int | float) -> bool:
    if prop.kind != "decimal":
        return True
    assert prop.precision is not None and prop.scale is not None
    try:
        value = Decimal(str(native)).normalize()
    except InvalidOperation:
        return False
    _, digits, exponent = value.as_tuple()
    if not isinstance(exponent, int):
        return False
    fractional = max(-exponent, 0)
    integer_digits = max(len(digits) + exponent, 0)
    total_digits = integer_digits + fractional
    return fractional <= prop.scale and total_digits <= prop.precision


def _integer_shape_matches(prop: NumberProperty, native: int) -> bool:
    if prop.kind != "integer":
        return True
    if prop.unsigned is True and native < 0:
        return False
    if prop.bits is None:
        return True
    if prop.unsigned is True:
        return native <= (1 << prop.bits) - 1
    if prop.unsigned is False:
        minimum = -(1 << (prop.bits - 1))
        maximum = (1 << (prop.bits - 1)) - 1
        return minimum <= native <= maximum
    return True


def _multiple_matches(prop: NumberProperty, native: int | float) -> bool:
    if prop.multiple_of is None:
        return True
    try:
        value = Decimal(str(native))
        multiple = Decimal(str(prop.multiple_of))
        return value % multiple == 0
    except InvalidOperation:
        return math.isclose(native / prop.multiple_of, round(native / prop.multiple_of))


def _number_matches(prop: NumberProperty, native: object) -> bool:
    if prop.kind == "integer":
        if type(native) is not int:
            return False
        assert isinstance(native, int)
        if not _integer_shape_matches(prop, native):
            return False
    else:
        if type(native) not in {int, float}:
            return False
        assert isinstance(native, (int, float))
        if not math.isfinite(float(native)):
            return False
    assert isinstance(native, (int, float))
    if not _decimal_shape_matches(prop, native) or not _multiple_matches(prop, native):
        return False
    if prop.range is not None:
        if prop.range.min is not None and native < prop.range.min:
            return False
        if prop.range.max is not None and native > prop.range.max:
            return False
    return True


def _primitive_matches(prop: PrimitiveProperty, value: CanonicalValue) -> bool:
    native = value.root
    if isinstance(prop, StringProperty):
        if not isinstance(native, str):
            return False
        if not _length_matches(prop.length, len(native)) or not _patterns_match(prop, native):
            return False
        return prop.format is None or _string_format_matches(prop.format, native)
    if isinstance(prop, JsonProperty):
        return False  # a document is not authored as a literal
    if isinstance(prop, FileProperty):
        return False  # a file has no literal value
    if isinstance(prop, BooleanProperty):
        return type(native) is bool
    assert isinstance(prop, NumberProperty)
    return _number_matches(prop, native)


def _primitive_type_matches(name: str, value: CanonicalValue) -> bool:
    native = value.root
    if name == "string":
        return isinstance(native, str)
    if name == "boolean":
        return type(native) is bool
    if type(native) not in {int, float}:
        return False
    assert isinstance(native, (int, float))
    return math.isfinite(float(native))
