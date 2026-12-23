from __future__ import annotations

from pydantic import Field

from dryv.engine.contracts.generation.context.common import ContextModel


class SemanticValueClassificationContext(ContextModel):
    property: bool = False
    schema_: bool = Field(default=False, validation_alias="schema", serialization_alias="schema")
    unknown: bool = False
    dynamic: bool = False
    geometry: bool = False
    primitive: bool = False
    enum: bool = False
    composite: bool = False
    literal: bool = False
    union: bool = False
    record: bool = False
    tuple: bool = False
    generic: bool = False
    temporal: bool = False
    string: bool = False
    number: bool = False
    boolean: bool = False
    file: bool = False
    integer: bool = False
    decimal: bool = False
    float: bool = False
    double: bool = False
    money: bool = False
    text: bool = False
    uuid: bool = False
    ulid: bool = False
    email: bool = False
    url: bool = False
    uri: bool = False
    hostname: bool = False
    ip: bool = False
    ipv4: bool = False
    ipv6: bool = False
    phone: bool = False
    e164: bool = False
    slug: bool = False
    hex_color: bool = False
    base64: bool = False
    hex: bool = False
    jwt: bool = False
    semver: bool = False
    mime_type: bool = False
    locale: bool = False
    language_tag: bool = False
    country_code: bool = False
    currency_code: bool = False
    path: bool = False
    file_path: bool = False
    file_name: bool = False
    regex: bool = False
    html: bool = False
    markdown: bool = False
    json_: bool = Field(default=False, validation_alias="json", serialization_alias="json")
    yaml: bool = False
    xml: bool = False
    csv: bool = False
    date: bool = False
    time: bool = False
    date_time: bool = False
    instant: bool = False
    zoned_date_time: bool = False
    duration: bool = False
    interval: bool = False
    year_month: bool = False
    month_day: bool = False


class PrimitiveClassificationContext(ContextModel):
    string: bool = False
    number: bool = False
    boolean: bool = False
    file: bool = False
    integer: bool = False
    decimal: bool = False
    float: bool = False
    double: bool = False
    money: bool = False
    text: bool = False
    uuid: bool = False
    ulid: bool = False
    email: bool = False
    url: bool = False
    uri: bool = False
    hostname: bool = False
    ip: bool = False
    ipv4: bool = False
    ipv6: bool = False
    phone: bool = False
    e164: bool = False
    slug: bool = False
    hex_color: bool = False
    base64: bool = False
    hex: bool = False
    jwt: bool = False
    semver: bool = False
    mime_type: bool = False
    locale: bool = False
    language_tag: bool = False
    country_code: bool = False
    currency_code: bool = False
    path: bool = False
    file_path: bool = False
    file_name: bool = False
    regex: bool = False
    html: bool = False
    markdown: bool = False
    json_: bool = Field(default=False, validation_alias="json", serialization_alias="json")
    yaml: bool = False
    xml: bool = False
    csv: bool = False


class TemporalClassificationContext(ContextModel):
    date: bool = False
    time: bool = False
    date_time: bool = False
    instant: bool = False
    zoned_date_time: bool = False
    duration: bool = False
    interval: bool = False
    year_month: bool = False
    month_day: bool = False


class RelationClassificationContext(ContextModel):
    one_to_one: bool = False
    one_to_many: bool = False
    many_to_one: bool = False
    many_to_many: bool = False


class RelationLifecycleClassificationContext(ContextModel):
    restrict: bool = False
    cascade: bool = False
    detach: bool = False
    reset: bool = False


class HttpMethodClassificationContext(ContextModel):
    get: bool = False
    post: bool = False
    put: bool = False
    patch: bool = False
    delete: bool = False
    head: bool = False
    options: bool = False
    trace: bool = False


class HttpInputClassificationContext(ContextModel):
    path: bool = False
    query: bool = False
    query_object: bool = False
    header: bool = False
    cookie: bool = False
    precondition: bool = False
    body: bool = False
    multipart: bool = False
    form: bool = False


class HttpPathSegmentClassificationContext(ContextModel):
    literal: bool = False
    parameter: bool = False


class RepresentationClassificationContext(ContextModel):
    json_: bool = Field(default=False, validation_alias="json", serialization_alias="json")
    xml: bool = False
    csv: bool = False
    text: bool = False
    bytes: bool = False
    event_stream: bool = False
    json_lines: bool = False
    json_seq: bool = False
    problem: bool = False


class InvariantFormClassificationContext(ContextModel):
    comparison: bool = False
    all: bool = False
    any: bool = False
    any_of_all: bool = False
    all_of_any: bool = False
    opaque: bool = False


class ComparisonClassificationContext(ContextModel):
    equal: bool = False
    not_equal: bool = False
    less_than: bool = False
    less_than_or_equal: bool = False
    greater_than: bool = False
    greater_than_or_equal: bool = False


class OperandClassificationContext(ContextModel):
    field: bool = False
    literal: bool = False
    arithmetic: bool = False


class ArithmeticClassificationContext(ContextModel):
    add: bool = False
    subtract: bool = False
    multiply: bool = False
    divide: bool = False
