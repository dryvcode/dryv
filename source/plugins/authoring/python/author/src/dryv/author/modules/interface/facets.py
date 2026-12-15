"""HTTP is an operation facet; every transport mapping is explicit."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any, ClassVar, Generic, Literal, Protocol, Self, TypeVar, cast

from dryv.author.contracts import (
    DailyScheduleState,
    DeclRef,
    HttpInputState,
    HttpOutputState,
    HttpResponseHeaderState,
    IntervalScheduleState,
    OperationPortRefState,
    RepresentationState,
)
from dryv.author.modules.behavior.behavior import (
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
from dryv.author.modules.behavior.behavior import event_stream as _event_stream
from dryv.author.modules.behavior.behavior import form as _form
from dryv.author.modules.behavior.behavior import header as _header
from dryv.author.modules.behavior.behavior import http as _http
from dryv.author.modules.behavior.behavior import json as _json
from dryv.author.modules.behavior.behavior import json_lines as _json_lines
from dryv.author.modules.behavior.behavior import json_seq as _json_seq
from dryv.author.modules.behavior.behavior import multipart as _multipart
from dryv.author.modules.behavior.behavior import path as _path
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
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.interface.credentials import Credential
from dryv.author.modules.schema.fields import Field, FieldInfo, Schema, fields_of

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
class Response(_TransportHandle[HttpOutputState]):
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
    exclude: tuple[Field[Any], ...] = (),
    body: bool = True,
) -> Response:
    result = Response._of(
        _respond(
            int(status) if isinstance(status, HTTPStatus) else status,
            *(item._state for item in representations),
            headers=tuple(item._state for item in headers),
            exclude=tuple(item.reference().field for item in exclude),
            body=body,
        )
    )
    object.__setattr__(
        result,
        "_fields",
        (
            *(item._field for item in headers if item._field is not None),
            *cast("tuple[FieldInfo, ...]", exclude),
        ),
    )
    return result


def empty(status: int = 204) -> Response:
    """Sends no body, even when the operation has an output."""
    return respond(status, body=False)


class DescribedFacet(Protocol):
    def description(self, value: str) -> object: ...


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

    def _validate_attachment(self, operation: OperationDeclaration) -> None:
        if self._owner is not None and self._owner != operation.ref():
            raise AuthoringError("Transport facet belongs to a different operation")

    def _attach(self, operation: OperationDeclaration) -> None:
        self._validate_attachment(operation)
        self._owner = operation.ref()


class WebSocket(_TransportFacet[WebSocketFacet]):
    def __init__(self, path: str) -> None:
        super().__init__(_websocket(path))


class Rpc(_TransportFacet[RpcFacet]):
    def __init__(self, method: str | None = None) -> None:
        super().__init__(_rpc(method))


@dataclass(frozen=True)
class Interval:
    seconds: int


@dataclass(frozen=True)
class Daily:
    hour: int
    minute: int = 0
    time_zone: str = "UTC"


class Schedule(_TransportFacet[ScheduleFacet]):
    def __init__(self, value: Interval | Daily) -> None:
        state: DailyScheduleState | IntervalScheduleState
        if isinstance(value, Interval):
            state = interval(value.seconds)
        else:
            state = daily(value.hour, value.minute, value.time_zone)
        super().__init__(_schedule(state))


class Http:
    Status: ClassVar[type[HTTPStatus]] = HTTPStatus

    @classmethod
    def get(cls, path: str) -> Http:
        return cls("GET", path)

    @classmethod
    def post(cls, path: str) -> Http:
        return cls("POST", path)

    @classmethod
    def put(cls, path: str) -> Http:
        return cls("PUT", path)

    @classmethod
    def patch(cls, path: str) -> Http:
        return cls("PATCH", path)

    @classmethod
    def delete(cls, path: str) -> Http:
        return cls("DELETE", path)

    @classmethod
    def head(cls, path: str) -> Http:
        return cls("HEAD", path)

    @classmethod
    def options(cls, path: str) -> Http:
        return cls("OPTIONS", path)

    @classmethod
    def trace(cls, path: str) -> Http:
        return cls("TRACE", path)

    def __init__(
        self,
        method: Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "TRACE"],
        path: str,
    ) -> None:
        self.raw = _http(method, path)
        self.owner: OperationPortRefState | None = None
        self.attached: OperationDeclaration | None = None

    def ensure_mutable(self) -> None:
        if self.attached is not None:
            raise AuthoringError("An attached HTTP facet cannot be mutated; build a new facet")

    def claim(self, port: OperationPortRefState) -> None:
        self.ensure_mutable()
        if self.owner is not None and self.owner.operation != port.operation:
            raise AuthoringError("HTTP ports must belong to the same operation")
        self.owner = port
        if self.attached is not None and port.operation != self.attached.ref():
            raise AuthoringError("HTTP binding belongs to a different operation")

    def input(self, port: InputPort[S] | InputField[T], source: InputSource) -> Http:
        require_input(port)
        self.claim(port.port if isinstance(port, InputField) else port.ref)
        self.raw.input(port.port if isinstance(port, InputField) else port.ref, source._state)
        return self

    def place(
        self,
        port: InputPort[S],
        *,
        path: Mapping[str, Field[Any]] | None = None,
        query: Sequence[Field[Any]] = (),
        headers: Mapping[str, Field[Any]] | None = None,
        cookies: Mapping[str, Field[Any]] | None = None,
    ) -> Http:
        """Binds every field of an input. In order: what is written here, a name in the address,
        then the method's place (query for get, head and delete; JSON body for the rest)."""
        schema = port.schema
        if not isinstance(schema, type):
            raise AuthoringError(
                "place() needs a schema or inline input; bind a projection by hand"
            )
        fields = fields_of(schema)
        written: dict[str, InputSource] = {}

        def put(field: Field[Any], source: InputSource) -> None:
            name = port.field(field).field.name
            if name in written:
                raise AuthoringError(f"input {name!r} is placed twice")
            written[name] = source

        for name, field in (path or {}).items():
            put(field, InputSource._of(_path(name)))
        for field in query:
            put(field, InputSource._of(_query(port.field(field).field.name)))
        for name, field in (headers or {}).items():
            put(field, InputSource._of(_header(name)))
        for name, field in (cookies or {}).items():
            put(field, InputSource._of(_cookie(name)))
        address = set(re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", self.raw.path))
        for name, info in fields.items():
            source = written.get(name)
            if source is None:
                if name in address:
                    source = InputSource._of(_path(name))
                elif self.raw.method in {"GET", "HEAD", "DELETE"}:
                    source = InputSource._of(_query(name))
                elif self.raw.method in {"POST", "PUT", "PATCH"}:
                    source = InputSource._of(_body(None))
                else:
                    raise AuthoringError(f"input {name!r} has no place for {self.raw.method}")
            self.input(port.field(cast(Field[Any], info)), source)
        return self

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
        self, port: OutputPort[S] | ValueOutput[T] | ArrayOutput[T], response: Response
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
        if fields and (
            any(field.owner is not schema for field in fields)
            or (many and response._state.headers and any(h.field for h in response._state.headers))
        ):
            raise AuthoringError("Response field belongs to a different output schema")
        self.claim(port.ref)
        self.raw.output(port.ref, response._state)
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


def require_input(value: object) -> None:
    if not isinstance(value, (InputPort, InputField)):
        raise AuthoringError("HTTP input requires an input port")


def require_output(value: object) -> None:
    if not isinstance(value, (OutputPort, ValueOutput, ArrayOutput)):
        raise AuthoringError("HTTP output requires an output port")


class HttpFactory:
    def get(self, path: str) -> Http:
        return Http.get(path)

    def post(self, path: str) -> Http:
        return Http.post(path)

    def put(self, path: str) -> Http:
        return Http.put(path)

    def patch(self, path: str) -> Http:
        return Http.patch(path)

    def delete(self, path: str) -> Http:
        return Http.delete(path)

    def head(self, path: str) -> Http:
        return Http.head(path)

    def options(self, path: str) -> Http:
        return Http.options(path)

    def trace(self, path: str) -> Http:
        return Http.trace(path)


http = HttpFactory()
