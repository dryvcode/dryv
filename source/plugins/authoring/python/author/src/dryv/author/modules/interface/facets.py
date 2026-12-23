"""HTTP is an operation facet; every transport mapping is explicit."""

from __future__ import annotations

import re
from collections.abc import Sequence
from copy import copy
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any, ClassVar, Generic, Literal, Protocol, Self, TypeVar, cast

from dryv.author.contracts import (
    DailyScheduleState,
    DeclRef,
    HttpFacetState,
    HttpFileState,
    HttpInputState,
    HttpOutputState,
    HttpResponseHeaderState,
    IntervalScheduleState,
    OperationPortRefState,
    QueryStyleState,
    RepresentationState,
)
from dryv.author.contracts import NoteLabel as WireNoteLabel
from dryv.author.contracts.foundation.metadata import KindChoice
from dryv.author.modules.behavior.behavior import (
    DurationInput,
    Inherit,
    OperationDeclaration,
    RpcFacet,
    ScheduleFacet,
    WebSocketFacet,
    daily,
    interval,
)
from dryv.author.modules.behavior.behavior import body as _body
from dryv.author.modules.behavior.behavior import bytes_ as _bytes_
from dryv.author.modules.behavior.behavior import cookie as _cookie
from dryv.author.modules.behavior.behavior import csv as _csv
from dryv.author.modules.behavior.behavior import daily_at as _daily_at
from dryv.author.modules.behavior.behavior import event_stream as _event_stream
from dryv.author.modules.behavior.behavior import form as _form
from dryv.author.modules.behavior.behavior import header as _header
from dryv.author.modules.behavior.behavior import http as _http
from dryv.author.modules.behavior.behavior import json as _json
from dryv.author.modules.behavior.behavior import json_lines as _json_lines
from dryv.author.modules.behavior.behavior import json_seq as _json_seq
from dryv.author.modules.behavior.behavior import multipart as _multipart
from dryv.author.modules.behavior.behavior import path as _path
from dryv.author.modules.behavior.behavior import precondition as _precondition
from dryv.author.modules.behavior.behavior import problem as _problem
from dryv.author.modules.behavior.behavior import query as _query
from dryv.author.modules.behavior.behavior import query_object as _query_object
from dryv.author.modules.behavior.behavior import representation as _representation
from dryv.author.modules.behavior.behavior import respond as _respond
from dryv.author.modules.behavior.behavior import response_header as _response_header
from dryv.author.modules.behavior.behavior import rpc as _rpc
from dryv.author.modules.behavior.behavior import schedule as _schedule
from dryv.author.modules.behavior.behavior import text as _text
from dryv.author.modules.behavior.behavior import websocket as _websocket
from dryv.author.modules.behavior.behavior import xml as _xml
from dryv.author.modules.behavior.handles import Failure
from dryv.author.modules.behavior.operations import (
    ArrayOutput,
    InputField,
    InputPort,
    OutputPort,
    ValueOutput,
)
from dryv.author.modules.composition.facets import HttpScope
from dryv.author.modules.foundation.core import AuthoringError, Ref
from dryv.author.modules.foundation.metadata import explanation_kind
from dryv.author.modules.foundation.property import Property
from dryv.author.modules.interface.credentials import Credential
from dryv.author.modules.schema.fields import (
    Field,
    FieldInfo,
    FieldInspection,
    Input,
    ProjectionSchema,
    Schema,
    field_shape,
    fields_of,
)

S = TypeVar("S", bound=Schema)
T = TypeVar("T")


State = TypeVar("State")


@dataclass(frozen=True, init=False)
class _TransportHandle(Generic[State]):
    _state: State

    def __init__(self) -> None:
        raise TypeError("Use HTTP mapping and representation factories")

    @classmethod
    def _of(cls, state: State) -> Self:
        result = object.__new__(cls)
        object.__setattr__(result, "_state", state)
        return result


@dataclass(frozen=True, init=False)
class InputSource(_TransportHandle[HttpInputState]):
    pass


@dataclass(frozen=True, init=False)
class ResponseHandle(_TransportHandle[HttpOutputState]):
    _fields: tuple[FieldInfo, ...] = ()

    @property
    def status(self) -> int:
        return self._state.status


@dataclass(frozen=True, init=False)
class Representation(_TransportHandle[RepresentationState]):
    @property
    def kind(self) -> str:
        return self._state.kind

    @property
    def media_type(self) -> str | None:
        return self._state.media_type


@dataclass(frozen=True, init=False)
class ResponseHeader(_TransportHandle[HttpResponseHeaderState]):
    _field: FieldInfo | None = None

    @property
    def name(self) -> str:
        return self._state.name


def representation(kind: str, media_type: str | None = None) -> Representation:
    return Representation._of(_representation(kind, media_type))


def json(media_type: str | None = None) -> Representation:
    return Representation._of(_json(media_type))


def xml(media_type: str | None = None) -> Representation:
    return Representation._of(_xml(media_type))


def csv(media_type: str | None = None) -> Representation:
    return Representation._of(_csv(media_type))


def text(media_type: str | None = None) -> Representation:
    return Representation._of(_text(media_type))


def bytes_(media_type: str | None = None) -> Representation:
    return Representation._of(_bytes_(media_type))


def json_lines(media_type: str | None = None) -> Representation:
    return Representation._of(_json_lines(media_type))


def json_seq(media_type: str | None = None) -> Representation:
    return Representation._of(_json_seq(media_type))


def problem(media_type: str | None = None) -> Representation:
    return Representation._of(_problem(media_type))


def event_stream(media_type: str | None = None) -> Representation:
    return Representation._of(_event_stream(media_type))


JSON = json()
XML = xml()
CSV = csv()
TEXT = text()
BYTES = bytes_()
JSONL = json_lines()
JSONSEQ = json_seq()
PROBLEM = problem()
STREAM = event_stream()
MULTIPART = representation("multipart")
"""Each body field travels as its own part, named as the field is."""
_BODYLESS = frozenset({"GET", "HEAD", "DELETE"})


def body(value: Representation | None = None) -> InputSource:
    return InputSource._of(_body(None if value is None else value._state))


def path(name: str, *, exposed: bool = False) -> InputSource:
    """`exposed=True` allows a sensitive value here, for example an emailed link."""
    return InputSource._of(_path(name, exposed=exposed))


def query(name: str, *, exposed: bool = False) -> InputSource:
    return InputSource._of(_query(name, exposed=exposed))


def query_object(*, exposed: bool = False) -> InputSource:
    return InputSource._of(_query_object(exposed=exposed))


def header(name: str) -> InputSource:
    return InputSource._of(_header(name))


def cookie(name: str) -> InputSource:
    return InputSource._of(_cookie(name))


def multipart(name: str) -> InputSource:
    return InputSource._of(_multipart(name))


def form(name: str) -> InputSource:
    return InputSource._of(_form(name))


def response_header(
    name: str, *, value: str | None = None, field: FieldInfo | None = None
) -> ResponseHeader:
    if field is not None:
        field.reference()
    result = ResponseHeader._of(
        _response_header(name, value=value, field=None if field is None else field.name)
    )
    object.__setattr__(result, "_field", field)
    return result


def respond(
    status: int,
    *representations: Representation,
    headers: tuple[ResponseHeader, ...] = (),
    entity_tag: Field[Any] | None = None,
    paging: PagingStyle | None = None,
    file: File | None = None,
    exclude: tuple[Field[Any], ...] = (),
    body: bool = True,
) -> ResponseHandle:
    result = ResponseHandle._of(
        _respond(
            int(status) if isinstance(status, HTTPStatus) else status,
            *(item._state for item in representations),
            headers=tuple(item._state for item in headers),
            entity_tag=None if entity_tag is None else entity_tag.reference().field,
            paging=paging,
            file=None
            if file is None
            else HttpFileState(
                file.content.reference().field,
                None if file.file_name is None else file.file_name.reference().field,
                None if file.content_type is None else file.content_type.reference().field,
            ),
            exclude=tuple(item.reference().field for item in exclude),
            body=body,
        )
    )
    object.__setattr__(
        result,
        "_fields",
        (
            *(item._field for item in headers if item._field is not None),
            *(() if entity_tag is None else (cast("FieldInfo", entity_tag),)),
            *(
                ()
                if file is None
                else tuple(
                    item for item in (file.content, file.file_name, file.content_type) if item
                )
            ),
            *cast("tuple[FieldInfo, ...]", exclude),
        ),
    )
    return result


@dataclass(frozen=True)
class RestOf:
    """Written as `body=RestOf(SaveInput)`: every field of that input not placed elsewhere goes to the body."""

    schema: type[Schema]

    def __post_init__(self) -> None:
        if not (isinstance(self.schema, type) and issubclass(self.schema, Schema)):
            raise AuthoringError("RestOf takes the input schema whose remaining fields it names")


@dataclass(frozen=True)
class Named:
    """A field placed under a wire name that differs from its own."""

    field: FieldInfo
    name: str
    # Allows a sensitive value in the address, for example an emailed link.
    exposed: bool = False
    # The `If-Match` precondition rather than an ordinary header.
    precondition: bool = False


ArrayStyle = Literal["repeat", "comma", "brackets"]
ObjectStyle = Literal["flat", "deep"]
DateStyle = Literal["iso", "epoch"]

PagingStyle = Literal["body", "link-header"]
BODY: PagingStyle = "body"
LINK_HEADER: PagingStyle = "link-header"
REPEAT: ArrayStyle = "repeat"
COMMA: ArrayStyle = "comma"
BRACKETS: ArrayStyle = "brackets"
FLAT: ObjectStyle = "flat"
DEEP: ObjectStyle = "deep"
ISO: DateStyle = "iso"
EPOCH: DateStyle = "epoch"


@dataclass(frozen=True)
class QueryStyle:
    """How a query string carries arrays, objects and dates; unset means repeat, flat and iso.

    Written once on a scope (`HttpScope("/v1", style=QueryStyle(arrays=REPEAT, objects=DEEP))`) or
    on one route (`Http.get(...).query_style(...)`).
    """

    arrays: ArrayStyle | None = None
    objects: ObjectStyle | None = None
    dates: DateStyle | None = None

    def merged(self, over: QueryStyle | None) -> QueryStyle:
        """This style with the settings of `over` written on top."""
        if over is None:
            return self
        return QueryStyle(
            over.arrays or self.arrays, over.objects or self.objects, over.dates or self.dates
        )


@dataclass(frozen=True)
class File:
    """A download: the answer is the bytes of one file field, with an optional name and type.

    Written `Response(200, file=File(Export.data, file_name=Export.name))`. Every field is a
    required field of the operation output.
    """

    content: FieldInfo
    file_name: FieldInfo | None = None
    content_type: FieldInfo | None = None


@dataclass(frozen=True)
class EntityTag:
    """The output field sent as the `ETag`, written `headers=Etag(Draft.revision)`."""

    field: FieldInfo


def Etag(field: Field[Any]) -> EntityTag:
    """Send this required string output field as the `ETag`; a matching `If-None-Match` answers 304."""
    return EntityTag(cast("FieldInfo", field))


def IfMatch(field: Field[Any]) -> Named:
    """Place this optional string field as the `If-Match` precondition; a stale one answers 412."""
    return Named(cast("FieldInfo", field), "If-Match", precondition=True)


def named(field: Field[Any], name: str | None = None, *, exposed: bool = False) -> Named:
    """Write a different wire name, or `exposed=True`, at the placement, never inside the schema."""
    if name is None:
        name = cast("FieldInfo", field).name
    if not isinstance(name, str) or not name.strip():
        raise AuthoringError("named() needs a nonempty wire name")
    return Named(cast("FieldInfo", field), name, exposed)


def _precondition_values(value: object | None) -> list[Named]:
    if isinstance(value, (list, tuple)):
        return [item for entry in value for item in _precondition_values(entry)]
    return [value] if isinstance(value, Named) and value.precondition else []


def _plain_headers(value: object | None) -> object | None:
    if isinstance(value, (list, tuple)):
        return [item for entry in value if (item := _plain_headers(entry)) is not None]
    return None if isinstance(value, Named) and value.precondition else value


def _exposed_names(value: object | None) -> set[str]:
    if isinstance(value, (list, tuple)):
        return {name for item in value for name in _exposed_names(item)}
    if isinstance(value, Named) and value.exposed:
        return {value.field.name}
    return set()


PlaceKind = Literal["path", "query", "headers", "cookies", "body", "form", "multipart"]
_PLACE_KINDS = frozenset({"path", "query", "headers", "cookies", "body", "form", "multipart"})
PlaceItem = Field[Any] | Named | type[Schema]
Place = PlaceItem | Sequence[PlaceItem]
BodyPlace = Place | RestOf | ProjectionSchema


def _is_inline(schema: object) -> bool:
    return isinstance(schema, type) and issubclass(schema, Input)


@dataclass(frozen=True, init=False)
class Request:
    """Where the parts of an operation input travel. A reusable value, or written inline.

    The placements are kept untyped because a field handle stored as an attribute would be read
    as a descriptor; their types are checked where they are given.
    """

    path: object | None
    query: object | None
    headers: object | None
    cookies: object | None
    body: object | None
    media: Representation | None
    form: object | None
    multipart: object | None
    # Written on a route to leave out an inherited field, or a whole inherited kind of place.
    drop: object | None
    replace: tuple[str, ...]

    def __init__(
        self,
        *,
        path: Place | None = None,
        query: BodyPlace | None = None,
        headers: Place | None = None,
        cookies: Place | None = None,
        body: BodyPlace | None = None,
        media: Representation | None = None,
        form: Place | None = None,
        multipart: Place | None = None,
        drop: Place | None = None,
        replace: Sequence[PlaceKind] = (),
    ) -> None:
        if any(kind not in _PLACE_KINDS for kind in replace):
            raise AuthoringError(
                "replace= names path, query, headers, cookies, body, form or multipart"
            )
        object.__setattr__(self, "path", path)
        object.__setattr__(self, "query", query)
        object.__setattr__(self, "headers", headers)
        object.__setattr__(self, "cookies", cookies)
        object.__setattr__(self, "body", body)
        object.__setattr__(self, "media", media)
        object.__setattr__(self, "form", form)
        object.__setattr__(self, "multipart", multipart)
        object.__setattr__(self, "drop", drop)
        object.__setattr__(self, "replace", tuple(replace))

    def used(self) -> bool:
        return bool(self.replace) or any(
            item is not None
            for item in (
                self.path,
                self.query,
                self.headers,
                self.cookies,
                self.body,
                self.media,
                self.form,
                self.multipart,
                self.drop,
            )
        )


@dataclass(frozen=True, init=False)
class Response:
    """The answer: an optional status, the schema, and what rides beside it."""

    status: int | None
    schema: type[Schema] | Property[Any] | None
    headers: tuple[ResponseHeader, ...]
    entity_tag: object | None
    paging: PagingStyle | None
    file: File | None
    media: tuple[Representation, ...]
    drop: tuple[Field[Any], ...]
    member: str | None
    alternatives: tuple[Response, ...]
    cookies: tuple[tuple[Credential, object], ...]
    location: object | None
    redirect: str | None
    stream: Representation | None

    def __init__(
        self,
        *values: int | type[Schema] | Property[Any],
        headers: Sequence[ResponseHeader | EntityTag] | EntityTag = (),
        cookies: Sequence[tuple[Credential, Field[Any]]] = (),
        location: str | Field[Any] | None = None,
        redirect: str | None = None,
        stream: Representation | None = None,
        file: File | None = None,
        media: Representation | Sequence[Representation] = (),
        drop: Sequence[Field[Any]] = (),
        member: str | None = None,
        paging: PagingStyle | None = None,
    ) -> None:
        status: int | None = None
        schema: type[Schema] | Property[Any] | None = None
        for index, value in enumerate(values):
            if isinstance(value, (int, HTTPStatus)) and not isinstance(value, bool):
                if index != 0:
                    raise AuthoringError("Response takes the status first, then the schema")
                status = int(value)
            elif isinstance(value, Property) or (
                isinstance(value, type) and issubclass(value, Schema)
            ):
                if schema is not None:
                    raise AuthoringError("Response takes one schema")
                schema = value
            else:
                raise AuthoringError("Response takes a status number and a schema class")
        if file is not None and (redirect is not None or stream is not None):
            raise AuthoringError("A file answer is neither a redirect nor a stream")
        if redirect is not None and (schema is not None or location is not None):
            raise AuthoringError("A redirect has no body and sets its own Location")
        object.__setattr__(self, "status", status)
        object.__setattr__(self, "schema", schema)
        listed = (headers,) if isinstance(headers, EntityTag) else tuple(headers)
        tags = [item for item in listed if isinstance(item, EntityTag)]
        if len(tags) > 1:
            raise AuthoringError("An answer has one entity tag")
        object.__setattr__(
            self, "headers", tuple(item for item in listed if isinstance(item, ResponseHeader))
        )
        object.__setattr__(self, "entity_tag", tags[0].field if tags else None)
        object.__setattr__(self, "file", file)
        object.__setattr__(
            self, "media", (media,) if isinstance(media, Representation) else tuple(media)
        )
        object.__setattr__(self, "drop", tuple(drop))
        object.__setattr__(self, "paging", paging)
        object.__setattr__(self, "member", member)
        object.__setattr__(self, "alternatives", ())
        object.__setattr__(self, "cookies", tuple(cookies))
        object.__setattr__(self, "location", location)
        object.__setattr__(self, "redirect", redirect)
        object.__setattr__(self, "stream", stream)

    @staticmethod
    def of(*values: int | type[Schema] | Property[Any], member: str, **keywords: Any) -> Response:
        """The first of several answers: `Response.of(200, Draft, member="draft")`.

        The operation output is a union property, and each answer names the union member it is
        for; chain the others with `.or_(...)`.
        """
        return Response(*values, member=member, **keywords)

    def or_(
        self, *values: int | type[Schema] | Property[Any], member: str, **keywords: Any
    ) -> Response:
        """Another answer for another member of the union output."""
        other = Response(*values, member=member, **keywords)
        if self.member is None:
            raise AuthoringError("Name the member of the first answer with Response.of(...)")
        if member == self.member or any(member == item.member for item in self.alternatives):
            raise AuthoringError(f"The union member {member!r} is answered twice")
        result = Response(member=self.member)
        for name in (
            "status",
            "schema",
            "headers",
            "entity_tag",
            "paging",
            "file",
            "media",
            "drop",
            "cookies",
            "location",
            "redirect",
            "stream",
            "member",
        ):
            object.__setattr__(result, name, getattr(self, name))
        object.__setattr__(result, "alternatives", (*self.alternatives, other))
        return result


# An answer with one of these statuses and no schema sends no body.
_NO_BODY_STATUS = frozenset({204, 205, 301, 302, 303, 304, 307, 308})

_DEFAULT_STATUS: dict[str, int] = {
    "GET": 200,
    "HEAD": 200,
    "PUT": 200,
    "PATCH": 200,
    "POST": 201,
    "DELETE": 200,
    "OPTIONS": 200,
    "TRACE": 200,
}


def _schemas_placed(value: object | None) -> list[type[Schema]]:
    """The schema classes a placement names as a whole, not field by field."""
    if isinstance(value, (list, tuple)):
        return [item for entry in value for item in _schemas_placed(entry)]
    if isinstance(value, type) and issubclass(value, Schema):
        return [value]
    return []


def _handles_placed(value: object | None) -> list[FieldInfo]:
    """The field handles a placement names one by one."""
    if isinstance(value, (list, tuple)):
        return [item for entry in value for item in _handles_placed(entry)]
    if isinstance(value, Named):
        return [value.field]
    if value is None or isinstance(value, (type, RestOf)):
        return []
    return [cast("FieldInfo", value)]


def _is_listed(handle: FieldInfo, listed: tuple[type[Schema], ...]) -> bool:
    """The same field handle: its schema is listed, or a listed field projects from it."""
    if handle.owner is None or any(handle.owner is item for item in listed):
        return True
    for item in listed:
        for field in fields_of(item).values():
            source: FieldInfo | None = field
            while source is not None:
                if source is handle:
                    return True
                source = source.source
    return False


def _wire_names(value: object | None) -> list[tuple[str, str]]:
    """(field name, wire name) for each field a placement names."""
    if value is None or isinstance(value, RestOf):
        return []
    if isinstance(value, (list, tuple)):
        return [pair for item in value for pair in _wire_names(item)]
    if isinstance(value, Named):
        return [(value.field.name, value.name)]
    if isinstance(value, type):
        return [(name, name) for name in fields_of(value)]
    field = cast("FieldInfo", value)
    return [(field.name, field.name)]


Req = Request
Res = Response


class DescribedFacet(Protocol):
    def description(self, value: str) -> object: ...
    def tags(self, *values: str) -> object: ...
    def roles(self, *values: str) -> object: ...
    def notes(self, kind: WireNoteLabel, text: str) -> object: ...


Facet = TypeVar("Facet", bound=DescribedFacet)


class _TransportFacet(Generic[Facet]):
    def __init__(self, raw: Facet) -> None:
        self.raw = raw
        self._owner: DeclRef | None = None

    def description(self, value: str) -> Self:
        if self._owner is not None:
            raise AuthoringError("Transport facet is already attached")
        self.raw.description(value)
        return self

    def tags(self, *values: str) -> Self:
        """Free-form tags on this facet."""
        self._detached()
        self.raw.tags(*values)
        return self

    def roles(self, *values: str) -> Self:
        """Role words of the operation this facet describes."""
        self._detached()
        self.raw.roles(*values)
        return self

    def notes(self, kind: KindChoice, text: str) -> Self:
        """A note on this facet."""
        self._detached()
        self.raw.notes(explanation_kind(kind), text)
        return self

    def _detached(self) -> None:
        if self._owner is not None:
            raise AuthoringError("Transport facet is already attached")

    def _validate_attachment(self, operation: OperationDeclaration) -> None:
        if self._owner is not None and self._owner != operation.ref():
            raise AuthoringError("Transport facet belongs to a different operation")

    def _attach(self, operation: OperationDeclaration) -> None:
        self._validate_attachment(operation)
        self._owner = operation.ref()


class WebSocket(_TransportFacet[WebSocketFacet]):
    def __init__(self, path: str) -> None:
        super().__init__(_websocket(path))

    def input(
        self, field: InputField[Any], *, path: str | None = None, opening: bool = False
    ) -> Self:
        """Place a non-streamed input from a `{name}` of the route or from the opening message."""
        self._detached()
        self.raw.input(field.port, path=path, opening=opening)
        return self

    def recheck(self, every: DurationInput) -> Self:
        """Authorize again at this interval while the connection stays open."""
        self._detached()
        self.raw.recheck(every)
        return self


_RPC_COMPONENT = re.compile(r"[A-Za-z][A-Za-z0-9_\-]*")


def _rpc_name(method: str, what: str = "RPC method") -> str:
    """A public RPC method: dot-separated components that begin with a letter; `rpc.` is reserved."""
    if not isinstance(method, str) or not method:
        raise AuthoringError(f"{what} must be a non-empty string")
    parts = method.split(".")
    if any(_RPC_COMPONENT.fullmatch(part) is None for part in parts):
        raise AuthoringError(
            f"{what} {method!r} is made of dot-separated components that begin with a letter "
            "and use letters, digits, underscores or hyphens"
        )
    if parts[0] == "rpc":
        raise AuthoringError(f"{what} {method!r} uses the reserved 'rpc.' prefix")
    return method


class RpcNamespace:
    """A shared public prefix: `FILES = Rpc.namespace("files")`, then `FILES("write")`.

    The prefix alone exposes nothing; each method is still named on its operation.
    """

    def __init__(self, prefix: str) -> None:
        self.prefix = _rpc_name(prefix, "RPC namespace")
        self._names: set[str] = set()

    def __call__(self, name: str) -> Rpc:
        method = _rpc_name(f"{self.prefix}.{name}" if name else self.prefix + ".", "RPC method")
        if method in self._names:
            raise AuthoringError(
                f"RPC method {method!r} is named twice in namespace {self.prefix!r}"
            )
        self._names.add(method)
        return Rpc(method)


class Rpc(_TransportFacet[RpcFacet]):
    def __init__(self, method: str | None = None) -> None:
        super().__init__(_rpc(None if method is None else _rpc_name(method)))

    @staticmethod
    def namespace(prefix: str) -> RpcNamespace:
        """Share a prefix between stable method names: `Rpc.namespace("files")("write")`."""
        return RpcNamespace(prefix)


@dataclass(frozen=True)
class Interval:
    seconds: int


@dataclass(frozen=True)
class Daily:
    hour: int
    minute: int = 0
    time_zone: str = "UTC"
    skipped: Literal["after", "skip"] | None = None
    repeated: Literal["first", "second", "both"] | None = None


class Schedule(_TransportFacet[ScheduleFacet]):
    def __init__(self, value: Interval | Daily) -> None:
        state: DailyScheduleState | IntervalScheduleState
        if isinstance(value, Interval):
            state = interval(value.seconds)
        else:
            state = daily(
                value.hour,
                value.minute,
                value.time_zone,
                skipped=value.skipped,
                repeated=value.repeated,
            )
        super().__init__(_schedule(state))

    def system(self) -> Self:
        """Run as a trusted system identity, never a caller; required with `across`."""
        self._detached()
        self.raw.system()
        return self

    def overlap(self, value: Literal["skip", "queue", "allow"]) -> Self:
        """A run that starts before the last ended; `allow` needs replay protection."""
        self._detached()
        self.raw.overlap(value)
        return self

    def missed(self, value: Literal["skip", "catch-up", "merge"]) -> Self:
        """Runs missed while the scheduler was down."""
        self._detached()
        self.raw.missed(value)
        return self

    def batch(self, records: int) -> Self:
        """The most records one run visits; required with `across`."""
        self._detached()
        self.raw.batch(records)
        return self

    @classmethod
    def daily(
        cls,
        *,
        at: str,
        zone: str = "UTC",
        skipped: Literal["after", "skip"] | None = None,
        repeated: Literal["first", "second", "both"] | None = None,
    ) -> Schedule:
        """Run once a day at local clock time `at` ("03:00") in a named IANA zone.

        `skipped` and `repeated` say what a daylight-saving gap or overlap does."""
        schedule = cls.__new__(cls)
        _TransportFacet.__init__(
            schedule, _schedule(_daily_at(at, zone, skipped=skipped, repeated=repeated))
        )
        return schedule

    @classmethod
    def every(cls, seconds: int) -> Schedule:
        """Run at a fixed interval in seconds."""
        return cls(Interval(seconds))


class Http:
    Status: ClassVar[type[HTTPStatus]] = HTTPStatus

    @classmethod
    def get(
        cls,
        path: str,
        *parts: Request | Response,
        scope: HttpScope | None = None,
        req: Representation | None = None,
    ) -> Http:
        return cls("GET", path, *parts, scope=scope, req=req)

    @classmethod
    def post(
        cls,
        path: str,
        *parts: Request | Response,
        scope: HttpScope | None = None,
        req: Representation | None = None,
    ) -> Http:
        return cls("POST", path, *parts, scope=scope, req=req)

    @classmethod
    def put(
        cls,
        path: str,
        *parts: Request | Response,
        scope: HttpScope | None = None,
        req: Representation | None = None,
    ) -> Http:
        return cls("PUT", path, *parts, scope=scope, req=req)

    @classmethod
    def patch(
        cls,
        path: str,
        *parts: Request | Response,
        scope: HttpScope | None = None,
        req: Representation | None = None,
    ) -> Http:
        return cls("PATCH", path, *parts, scope=scope, req=req)

    @classmethod
    def delete(
        cls,
        path: str,
        *parts: Request | Response,
        scope: HttpScope | None = None,
        req: Representation | None = None,
    ) -> Http:
        return cls("DELETE", path, *parts, scope=scope, req=req)

    @classmethod
    def head(
        cls,
        path: str,
        *parts: Request | Response,
        scope: HttpScope | None = None,
        req: Representation | None = None,
    ) -> Http:
        return cls("HEAD", path, *parts, scope=scope, req=req)

    @classmethod
    def options(
        cls,
        path: str,
        *parts: Request | Response,
        scope: HttpScope | None = None,
        req: Representation | None = None,
    ) -> Http:
        return cls("OPTIONS", path, *parts, scope=scope, req=req)

    @classmethod
    def trace(
        cls,
        path: str,
        *parts: Request | Response,
        scope: HttpScope | None = None,
        req: Representation | None = None,
    ) -> Http:
        return cls("TRACE", path, *parts, scope=scope, req=req)

    def __init__(
        self,
        method: Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "TRACE"],
        path: str,
        *parts: Request | Response,
        scope: HttpScope | None = None,
        req: Representation | None = None,
    ) -> None:
        self.raw = _http(method, path)
        self.owner: OperationPortRefState | None = None
        self.attached: OperationDeclaration | None = None
        self._parts: list[Request] = []
        self._answers: list[Response] = []
        self._resolved = False
        self._resolving = False
        self._whole = False
        self._scope: HttpScope | None = None
        self._query_style: QueryStyle | None = None
        self._scope = scope
        for part in parts:
            if isinstance(part, Request):
                self.input(part)
            else:
                self.output(part)
        if req is not None:
            self.input(media=req)

    def ensure_mutable(self) -> None:
        if self.attached is not None and not self._resolving:
            raise AuthoringError("An attached HTTP facet cannot be mutated; build a new facet")

    def claim(self, port: OperationPortRefState) -> None:
        self.ensure_mutable()
        if self.owner is not None and self.owner.operation != port.operation:
            raise AuthoringError("HTTP ports must belong to the same operation")
        self.owner = port
        if self.attached is not None and port.operation != self.attached.ref():
            raise AuthoringError("HTTP binding belongs to a different operation")

    def query_style(self, value: QueryStyle) -> Http:
        """How this route's query string carries arrays, objects and dates."""
        self.ensure_mutable()
        self._query_style = value
        return self

    def scope(self, value: HttpScope) -> Http:
        """Inherit the placements and success statuses of an HTTP scope on this route."""
        self.ensure_mutable()
        self._scope = value
        return self

    def _bind(self, port: OperationPortRefState, source: InputSource) -> None:
        self.claim(port)
        self.raw.input(port, source._state)

    def input(
        self,
        first: Request | None = None,
        *,
        path: Place | None = None,
        query: BodyPlace | None = None,
        headers: Place | None = None,
        cookies: Place | None = None,
        body: BodyPlace | None = None,
        media: Representation | None = None,
        form: Place | None = None,
        multipart: Place | None = None,
        drop: Place | None = None,
        replace: Sequence[PlaceKind] = (),
    ) -> Http:
        """Place the operation input: `.req(path=..., query=..., body=RestOf(Input))`.

        Takes exactly what `Request` takes, as keywords or as one `Request` value, and may be
        called more than once. Placements are expanded when the facet is attached to its
        operation. The leftover fields of an input are placed with `RestOf(Input)`; a field is
        never named by a string.
        """
        self.ensure_mutable()
        if first is not None and not isinstance(first, Request):
            raise AuthoringError("input() takes an Request or placements as keywords")
        if first is not None:
            self._parts.append(first)
        inline = Request(
            path=path,
            query=query,
            headers=headers,
            cookies=cookies,
            body=body,
            media=media,
            form=form,
            multipart=multipart,
            drop=drop,
            replace=replace,
        )
        if media is not None and any(part.media is not None for part in self._parts):
            raise AuthoringError("input() sets the request media more than once")
        if inline.used():
            self._parts.append(inline)
        return self

    def req(self, first: Request | None = None, **placements: Any) -> Http:
        """The request, written as `Req(...)` or as keywords: the short name of `input`."""
        return self.input(first, **placements)

    def res(self, *values: Any, **kwargs: Any) -> Http:
        """An answer, written as `Res(...)` or as `.res(200, Schema)`: the short name of `output`."""
        return self.output(*values, **kwargs)

    def resolved(
        self, input_port: object, output_port: object, scope: HttpScope | None
    ) -> HttpFacetState:
        """Resolve a fresh set of bindings for each composing application."""
        route = copy(self)
        route.raw = self.raw.for_snapshot()
        route._scope = scope
        route.resolve(input_port, output_port)
        return route.raw.to_state()

    def resolve(
        self,
        input_port: object | None,
        output_port: object | None,
        scope: HttpScope | None = None,
    ) -> None:
        """Turn written placements into the per-field bindings the contract records.

        A scope written on the route wins over the one the operation's group gives.
        """
        if self._resolved:
            return
        self._resolved = True
        self._resolving = True
        try:
            self._resolve(input_port, output_port, scope)
        finally:
            self._resolving = False

    def _resolve(
        self, input_port: object | None, output_port: object | None, scope: HttpScope | None
    ) -> None:
        if self._scope is None:
            self._scope = scope
        style = (
            QueryStyle()
            .merged(None if self._scope is None else self._scope.style)
            .merged(self._query_style)
        )
        if style != QueryStyle():
            self.raw.query_style(
                QueryStyleState(arrays=style.arrays, objects=style.objects, dates=style.dates)
            )
        scoped = self._scope is not None and bool(self._scope.inputs)
        multipart = (
            self._scope is not None
            and self._scope.req is MULTIPART
            and isinstance(input_port, InputPort)
            and self.raw.method not in _BODYLESS
        )
        if self._parts or scoped or multipart or (not self._whole and "{" in self.raw.path):
            self._resolve_input(input_port)
        for item in self._answers:
            self._resolve_output(item, output_port)

    def _place_projection(self, schema: ProjectionSchema, port: OperationPortRefState) -> None:
        # Builder projections have no Python field descriptors. Bind the registered
        # port itself so the Engine resolves its effective fields and policies.
        if len(self._parts) != 1 or (self._scope is not None and self._scope.inputs):
            raise AuthoringError("Place a builder projection once as a whole input")
        part = self._parts[0]
        if (
            any(
                value is not None
                for value in (
                    part.path,
                    part.headers,
                    part.cookies,
                    part.form,
                    part.multipart,
                    part.drop,
                )
            )
            or part.replace
            or "{" in self.raw.path
        ):
            raise AuthoringError("A builder projection cannot be split across placements")
        if part.query is schema and part.body is None:
            source = _query_object()
        elif part.body is schema and part.query is None:
            if self.raw.method in _BODYLESS:
                raise AuthoringError(f"{self.raw.method} has no body")
            media = part.media or (self._scope.req if self._scope else None)
            if media is MULTIPART:
                raise AuthoringError("Multipart requires individual fields")
            source = _body(None if media is None else media._state)
        else:
            raise AuthoringError("Place the registered input projection in body or query")
        self._whole = True
        self._bind(port, InputSource._of(source))

    def _resolve_input(self, port: object | None) -> None:
        ports = port if isinstance(port, tuple) else (port,)
        if not ports or not all(isinstance(item, InputPort) for item in ports):
            raise AuthoringError("Placements need an operation with an input")
        ports = cast("tuple[InputPort[Any], ...]", ports)
        port = ports[0]
        schema = port.schema
        if len(ports) == 1 and isinstance(schema, ProjectionSchema):
            self._place_projection(schema, port.ref)
            return
        if any(
            isinstance(place, ProjectionSchema)
            for part in self._parts
            for place in (part.query, part.body)
        ):
            raise AuthoringError("The placement must name the operation input projection")
        if not all(isinstance(item.schema, type) for item in ports):
            raise AuthoringError("A builder projection requires a single input")
        members: dict[str, FieldInfo] = {}
        owners: dict[str, InputPort[Any]] = {}
        for each in ports:
            for field_name, member in fields_of(cast("type", each.schema)).items():
                if field_name in members:
                    raise AuthoringError(
                        f"input field {field_name!r} appears in more than one listed input schema"
                    )
                members[field_name] = member
                owners[field_name] = each
        sources: dict[str, InputSource] = {}
        wanted_rest = False

        def entries(part: Request) -> list[tuple[str, str, str]]:
            """(field name, kind of place, wire name) for each field a part places."""
            found: list[tuple[str, str, str]] = []
            for kind, value in (
                ("precondition", _precondition_values(part.headers)),
                ("path", part.path),
                ("query", part.query),
                ("headers", _plain_headers(part.headers)),
                ("cookies", part.cookies),
                ("form", part.form),
                ("multipart", part.multipart),
            ):
                found.extend((name, kind, wire) for name, wire in _wire_names(value))
            if part.body is not None and not isinstance(part.body, RestOf):
                found.extend((name, "body", wire) for name, wire in _wire_names(part.body))
            return found

        exposed = {
            name
            for part in (*self._parts, *(() if self._scope is None else self._scope.inputs))
            for value in (part.path, part.query)
            if not isinstance(value, RestOf)
            for name in _exposed_names(value)
        }
        listed = tuple(
            item
            for each in ports
            for item in (each.schema, *getattr(each.schema, "__dryv_members__", ()))
            if isinstance(item, type) and issubclass(item, Schema)
        )
        for part in () if self._scope is None else self._scope.inputs:
            for value in (part.path, part.query, part.headers, part.cookies):
                for wanted in _schemas_placed(value):
                    if not any(wanted is item for item in listed):
                        raise AuthoringError(
                            f"the scope places {wanted.__name__}, which this operation does not "
                            "list in its input; write it there",
                            code="ir.http.inherited_field_unknown",
                        )
                for handle in _handles_placed(value):
                    if not _is_listed(handle, listed):
                        raise AuthoringError(
                            f"the scope places the field {handle.name!r}, which is not a field of "
                            "any schema this operation lists in its input",
                            code="ir.http.inherited_field_unknown",
                        )
        confirmed: dict[str, Ref] = {}
        if self._scope is not None:
            for part, policy in zip(self._scope.inputs, self._scope.confirmations, strict=True):
                if policy is None:
                    continue
                for name, _wire in _wire_names(part.path):
                    if name in confirmed and confirmed[name] != policy.ref:
                        raise AuthoringError(f"Two policies confirm the path field {name!r}")
                    confirmed[name] = policy.ref
        own = [item for part in self._parts for item in entries(part)]
        dropped = {name for part in self._parts for name, _ in _wire_names(part.drop)}
        replaced = {kind for part in self._parts for kind in part.replace}
        inherited: list[tuple[str, str, str]] = []
        for part in () if self._scope is None else self._scope.inputs:
            if isinstance(part.body, RestOf):
                raise AuthoringError(
                    "A scope places named fields; body=RestOf(...) is written on a route"
                )
            for item in entries(part):
                if item[0] not in members:
                    raise AuthoringError(
                        f"scope placement names {item[0]!r}, which this operation input does not have"
                    )
                if item[0] not in dropped and item[1] not in replaced:
                    inherited.append(item)
        merged: dict[str, tuple[str, str]] = {}
        for name, kind, wire in (*inherited, *own):
            if name not in members:
                raise AuthoringError(f"input has no field {name!r}")
            if name in merged and merged[name] != (kind, wire):
                raise AuthoringError(f"input field {name!r} is placed twice")
            merged[name] = (kind, wire)
        rest_names: set[str] = set()
        query_rest: set[str] = set()
        for part in self._parts:
            if isinstance(part.body, RestOf):
                wanted_rest = True
                rest_names |= {name for name in fields_of(part.body.schema) if name in members}
            if isinstance(part.query, RestOf):
                query_rest |= {name for name in fields_of(part.query.schema) if name in members}
        if query_rest & rest_names:
            raise AuthoringError(
                f"input field(s) {', '.join(sorted(query_rest & rest_names))} are in both "
                "query=RestOf(...) and body=RestOf(...)"
            )
        media = next((part.media for part in self._parts if part.media is not None), None)
        if media is None and self._scope is not None:
            media = self._scope.req
        # Multipart is not a body encoding: each field that travels in the body is its own part.
        multipart = media is MULTIPART and self.raw.method not in _BODYLESS
        for name, (kind, wire) in merged.items():
            if kind == "query":
                sources[name] = self._query_source(members.get(name), wire, name in exposed)
            elif kind == "path":
                sources[name] = InputSource._of(
                    _path(
                        wire,
                        exposed=name in exposed,
                        confirmed_by=confirmed.get(name),
                    )
                )
            elif kind == "headers":
                sources[name] = InputSource._of(_header(wire))
            elif kind == "cookies":
                sources[name] = InputSource._of(_cookie(wire))
            elif kind == "precondition":
                sources[name] = InputSource._of(_precondition())
            elif kind == "form":
                sources[name] = InputSource._of(_form(wire))
            elif kind == "multipart" or multipart:
                sources[name] = InputSource._of(_multipart(wire))
            else:
                sources[name] = InputSource._of(_body(None if media is None else media._state))
        address = re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", self.raw.path)
        root = "" if self._scope is None or self._scope.root == "/" else self._scope.root
        joined = re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", root + self.raw.path)
        path_wires = [wire for kind, wire in merged.values() if kind == "path"]
        if len(set(path_wires)) != len(path_wires):
            raise AuthoringError("Two input fields cannot bind the same path placeholder")
        for wire in sorted(set(path_wires) - set(joined)):
            raise AuthoringError(
                f"path field {wire!r} has no {{{wire}}} segment in the joined path "
                f"{root + self.raw.path!r}"
            )
        for name in joined:
            if name not in members and name not in path_wires:
                raise AuthoringError(f"address name {{{name}}} matches no input field")
        for name in address:
            if name in path_wires:
                continue
            if name in sources:
                raise AuthoringError(f"address name {{{name}}} is placed elsewhere")
            sources[name] = InputSource._of(_path(name))
        for name in [item for item in members if item not in sources and item in query_rest]:
            sources[name] = self._query_source(members.get(name), name)
        leftover = [name for name in members if name not in sources]
        if leftover and multipart:
            for name in leftover:
                sources[name] = InputSource._of(_multipart(name))
        elif leftover:
            if not wanted_rest:
                raise AuthoringError(
                    f"input field(s) {', '.join(leftover)} are not placed; place them or write "
                    "body=RestOf(...) or query=RestOf(...)"
                )
            outside = [name for name in leftover if name not in rest_names]
            if outside:
                raise AuthoringError(
                    f"input field(s) {', '.join(outside)} are not placed and are not in RestOf(...)"
                )
            if self.raw.method in _BODYLESS:
                raise AuthoringError(
                    f"{self.raw.method} has no body; place {', '.join(leftover)} in the query"
                )
            for name in leftover:
                sources[name] = InputSource._of(_body(None if media is None else media._state))
        elif wanted_rest and self.raw.method in {"GET", "HEAD", "DELETE"}:
            raise AuthoringError(f"body=RestOf(...) is refused on {self.raw.method}")
        if not merged and not address and len(self._parts) == 1:
            # One RestOf carries the whole input: record it as a single binding. A body rest of an
            # inline input has one port per field, so each of its fields is bound below.
            part = self._parts[0]
            if (
                isinstance(part.body, RestOf)
                and len(ports) == 1
                and not _is_inline(schema)
                and set(fields_of(part.body.schema)) == set(members)
            ):
                self._whole = True
                self._bind(
                    port.ref, InputSource._of(_body(None if media is None else media._state))
                )
                return
            if (
                isinstance(part.query, RestOf)
                and len(ports) == 1
                and set(fields_of(part.query.schema)) == set(members)
            ):
                self._whole = True
                self._bind(port.ref, InputSource._of(_query_object()))
                return
        for name in members:
            self._bind(owners[name].field(cast("Field[Any]", members[name])).port, sources[name])

    @staticmethod
    def _query_source(field: FieldInfo | None, wire: str, exposed: bool = False) -> InputSource:
        """A field that holds a schema is read from the query as an object, not as one value."""
        if field is not None and field_shape(field) is not None:
            return InputSource._of(_query_object(exposed=exposed))
        return InputSource._of(_query(wire, exposed=exposed))

    def _resolve_output(self, item: Response, port: object | None) -> None:
        if not isinstance(port, (OutputPort, ValueOutput, ArrayOutput)):
            raise AuthoringError("An answer needs an operation with an output")
        if item.alternatives:
            for each in (item, *item.alternatives):
                self._resolve_answer(each, port)
            return
        self._resolve_answer(item, port)

    def _paging_for(self, item: Response) -> PagingStyle | None:
        """The written paging, else the scope's when the answer's schema has a cursor field."""
        if item.paging is not None:
            return item.paging
        scope = None if self._scope is None else self._scope.paging
        if scope != "link-header" or not isinstance(item.schema, type):
            return None
        has_cursor = any(
            FieldInspection.cursor_usage(field.spec) for field in fields_of(item.schema).values()
        )
        return scope if has_cursor else None

    def _resolve_answer(
        self, item: Response, port: OutputPort[Any] | ValueOutput[Any] | ArrayOutput[Any]
    ) -> None:
        if (
            isinstance(item.schema, type)
            and isinstance(port, OutputPort)
            and item.schema is not port.schema
        ):
            raise AuthoringError("Response names a schema that is not the operation output")
        status = item.status
        extra: list[ResponseHeader] = list(item.headers)
        body_allowed = True
        if item.redirect is not None:
            status = status or 302
            extra.append(response_header("Location", value=item.redirect))
            body_allowed = False
        if item.location is not None:
            if isinstance(item.location, str):
                extra.append(response_header("Location", value=item.location))
            else:
                extra.append(response_header("Location", field=cast("FieldInfo", item.location)))
        status = (
            status
            or (None if self._scope is None else self._scope.success_status(self.raw.method))
            or _DEFAULT_STATUS[self.raw.method]
        )
        media = item.media
        if (
            not media
            and item.stream is None
            and self._scope is not None
            and self._scope.res is not None
        ):
            media = (self._scope.res,)
        response = respond(
            status,
            *media,
            *(() if item.stream is None else (item.stream,)),
            headers=tuple(extra),
            entity_tag=None if item.entity_tag is None else cast("Field[Any]", item.entity_tag),
            file=item.file,
            paging=self._paging_for(item),
            exclude=item.drop,
            body=body_allowed and not (item.schema is None and status in _NO_BODY_STATUS),
        )
        for credential, field in item.cookies:
            self.issue(credential, cast("Field[Any]", field))
        self._bind_output(port, response, item.member)

    def auth(self, *values: Credential) -> Http:
        """Accepts only these proofs; they must be among those its scope accepts."""
        self.ensure_mutable()
        if not values:
            raise AuthoringError("auth() names at least one credential")
        self.raw.auth(*(item.state for item in values))
        return self

    def issue(self, cookie_value: Credential, field: Field[Any]) -> Http:
        """Append a cookie binding. Each optional value is issued separately and omitted from the body."""
        self.ensure_mutable()
        self.raw.issue(cookie_value.state, field.reference().field)
        return self

    def clear(self, cookie_value: Credential) -> Http:
        self.ensure_mutable()
        self.raw.clear(cookie_value.state)
        return self

    def any_origin(self) -> Http:
        self.ensure_mutable()
        self.raw.any_origin()
        return self

    def description(self, value: str) -> Self:
        self.ensure_mutable()
        self.raw.description(value)
        return self

    def tags(self, *values: str) -> Self:
        """Free-form tags on this facet."""
        self.ensure_mutable()
        self.raw.tags(*values)
        return self

    def roles(self, *values: str) -> Self:
        """Role words of the operation this facet describes."""
        self.ensure_mutable()
        self.raw.roles(*values)
        return self

    def notes(self, kind: KindChoice, text: str) -> Self:
        """A note on this facet."""
        self.ensure_mutable()
        self.raw.notes(explanation_kind(kind), text)
        return self

    def failure(
        self, value: Failure, *, status: int, representation: Representation | None = None
    ) -> Http:
        self.ensure_mutable()
        self.raw.failure(
            value.ref,
            int(status) if isinstance(status, HTTPStatus) else status,
            None if representation is None else representation._state,
        )
        return self

    def output(
        self,
        first: Response | int | type[Schema],
        response: type[Schema] | None = None,
        *,
        headers: Sequence[ResponseHeader] = (),
        cookies: Sequence[tuple[Credential, Field[Any]]] = (),
        location: str | Field[Any] | None = None,
        redirect: str | None = None,
        stream: Representation | None = None,
        file: File | None = None,
        media: Representation | Sequence[Representation] = (),
        drop: Sequence[Field[Any]] = (),
    ) -> Http:
        """The answer: `.output(200, Draft)` or `.output(Response(...))`.

        Takes exactly what `Response` takes. A written answer is bound when the facet is attached.
        """
        self.ensure_mutable()
        if isinstance(first, Response):
            if response is not None or any(
                item for item in (headers, cookies, location, redirect, stream, file, media, drop)
            ):
                raise AuthoringError("An Response value stands alone")
            self._answers.append(first)
            return self
        values: list[int | type[Schema]] = [first]
        if response is not None:
            values.append(response)
        self._answers.append(
            Response(
                *values,
                headers=headers,
                cookies=cookies,
                location=location,
                redirect=redirect,
                stream=stream,
                file=file,
                media=media,
                drop=drop,
            )
        )
        return self

    def _bind_output(
        self,
        port: OutputPort[S] | ValueOutput[T] | ArrayOutput[T],
        response: ResponseHandle,
        member: str | None = None,
    ) -> Http:
        require_output(port)
        fields = response._fields
        many = isinstance(port, ArrayOutput)
        schema = (
            port.value
            if isinstance(port, ArrayOutput)
            else port.schema
            if isinstance(port, OutputPort)
            else None
        )
        if fields and member is not None and isinstance(port, ValueOutput):
            from dryv.author.contracts import ReferenceTypeState
            from dryv.author.modules.foundation.properties import UnionProperty
            from dryv.author.modules.schema.fields import schema_ref

            union = port.value.ref.declaration
            target = (
                union.to_state().members.get(member) if isinstance(union, UnionProperty) else None
            )
            if not isinstance(target, ReferenceTypeState) or any(
                field.owner is None or schema_ref(field.owner).ref() != target.ref
                for field in fields
            ):
                raise AuthoringError(f"Response field does not belong to union member {member!r}")
        elif fields and (
            any(field.owner is not schema for field in fields)
            or (many and response._state.headers and any(h.field for h in response._state.headers))
        ):
            raise AuthoringError("ResponseHandle field belongs to a different output schema")
        self.claim(port.ref)
        self.raw.output(port.ref, response._state, member)
        return self

    def _validate_attachment(self, operation: OperationDeclaration) -> None:
        if (self.owner is not None and self.owner.operation != operation.ref()) or (
            self.attached is not None and self.attached is not operation
        ):
            raise AuthoringError("HTTP binding belongs to a different operation")

    def attach(self, operation: OperationDeclaration) -> None:
        self._validate_attachment(operation)
        self.attached = operation
        operation.facets(http=self.raw)


@dataclass(frozen=True, kw_only=True)
class OperationFacets:
    http: Http | None = None
    websocket: WebSocket | None = None
    # `rpc=None` leaves the operation out of a scope's rpc default.
    rpc: Rpc | Inherit | None = Inherit.INHERIT
    schedule: Schedule | None = None

    @classmethod
    def of(cls, *values: Http | WebSocket | Rpc | Schedule | OperationFacets) -> OperationFacets:
        """One typed value per kind, in any order: `OperationFacets.of(Http.get(...), Rpc(...))`.

        A container may be mixed in; each kind may appear once. Leaving `Rpc` out keeps an
        inherited RPC default; `rpc=None` on the container opts the operation out.
        """
        slots: dict[str, Any] = {}

        def put(kind: str, value: Any) -> None:
            if kind in slots:
                raise AuthoringError(f"An operation takes one {kind} facet; {kind} is repeated")
            slots[kind] = value

        for value in values:
            if isinstance(value, OperationFacets):
                for kind in ("http", "websocket", "rpc", "schedule"):
                    item = getattr(value, kind)
                    if kind == "rpc" and isinstance(item, Inherit):
                        continue
                    if item is not None or kind == "rpc":
                        put(kind, item)
            elif isinstance(value, Http):
                put("http", value)
            elif isinstance(value, WebSocket):
                put("websocket", value)
            elif isinstance(value, Rpc):
                put("rpc", value)
            elif isinstance(value, Schedule):
                put("schedule", value)
            else:
                raise AuthoringError(
                    f"Not an operation facet: {value!r}; use Http, Rpc, WebSocket or Schedule"
                )
        return cls(**slots)


def require_input(value: object) -> None:
    if not isinstance(value, (InputPort, InputField)):
        raise AuthoringError("HTTP input requires an input port")


def require_output(value: object) -> None:
    if not isinstance(value, (OutputPort, ValueOutput, ArrayOutput)):
        raise AuthoringError("HTTP output requires an output port")


class HttpFactory:
    def get(
        self,
        path: str,
        *parts: Request | Response,
        scope: HttpScope | None = None,
        req: Representation | None = None,
    ) -> Http:
        return Http.get(path, *parts, scope=scope, req=req)

    def post(
        self,
        path: str,
        *parts: Request | Response,
        scope: HttpScope | None = None,
        req: Representation | None = None,
    ) -> Http:
        return Http.post(path, *parts, scope=scope, req=req)

    def put(
        self,
        path: str,
        *parts: Request | Response,
        scope: HttpScope | None = None,
        req: Representation | None = None,
    ) -> Http:
        return Http.put(path, *parts, scope=scope, req=req)

    def patch(
        self,
        path: str,
        *parts: Request | Response,
        scope: HttpScope | None = None,
        req: Representation | None = None,
    ) -> Http:
        return Http.patch(path, *parts, scope=scope, req=req)

    def delete(
        self,
        path: str,
        *parts: Request | Response,
        scope: HttpScope | None = None,
        req: Representation | None = None,
    ) -> Http:
        return Http.delete(path, *parts, scope=scope, req=req)

    def head(
        self,
        path: str,
        *parts: Request | Response,
        scope: HttpScope | None = None,
        req: Representation | None = None,
    ) -> Http:
        return Http.head(path, *parts, scope=scope, req=req)

    def options(
        self,
        path: str,
        *parts: Request | Response,
        scope: HttpScope | None = None,
        req: Representation | None = None,
    ) -> Http:
        return Http.options(path, *parts, scope=scope, req=req)

    def trace(
        self,
        path: str,
        *parts: Request | Response,
        scope: HttpScope | None = None,
        req: Representation | None = None,
    ) -> Http:
        return Http.trace(path, *parts, scope=scope, req=req)


http = HttpFactory()
