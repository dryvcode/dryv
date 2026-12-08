"""HTTP is an operation facet; every transport mapping is explicit."""

from __future__ import annotations

from dataclasses import dataclass
from http import HTTPStatus
from typing import ClassVar, Literal, TypeVar

import dryv.author as author
from dryv.author.state import (
    DailyScheduleState,
    HttpInputState,
    HttpOutputState,
    HttpResponseHeaderState,
    IntervalScheduleState,
    OperationPortRefState,
    RepresentationState,
)

from .contracts import Failure
from .foundation import FieldInfo, Schema
from .operations import InputField, InputPort, OutputPort, ValueOutput

S = TypeVar("S", bound=Schema)
T = TypeVar("T")


@dataclass(frozen=True)
class InputSource:
    raw: HttpInputState


@dataclass(frozen=True)
class Response:
    raw: HttpOutputState
    fields: tuple[FieldInfo, ...] = ()


@dataclass(frozen=True)
class Representation:
    raw: RepresentationState


@dataclass(frozen=True)
class ResponseHeader:
    raw: HttpResponseHeaderState
    field: FieldInfo | None = None


def representation(kind: str, media_type: str | None = None) -> Representation:
    return Representation(author.representation(kind, media_type))


def json(media_type: str | None = None) -> Representation:
    return Representation(author.json(media_type))


def xml(media_type: str | None = None) -> Representation:
    return Representation(author.xml(media_type))


def csv(media_type: str | None = None) -> Representation:
    return Representation(author.csv(media_type))


def text(media_type: str | None = None) -> Representation:
    return Representation(author.text(media_type))


def bytes_(media_type: str | None = None) -> Representation:
    return Representation(author.bytes_(media_type))


def event_stream(media_type: str | None = None) -> Representation:
    return Representation(author.event_stream(media_type))


def body(value: Representation | None = None) -> InputSource:
    return InputSource(author.body(None if value is None else value.raw))


def path(name: str) -> InputSource:
    return InputSource(author.path(name))


def query(name: str) -> InputSource:
    return InputSource(author.query(name))


def query_object() -> InputSource:
    return InputSource(author.query_object())


def header(name: str) -> InputSource:
    return InputSource(author.header(name))


def cookie(name: str) -> InputSource:
    return InputSource(author.cookie(name))


def multipart(name: str) -> InputSource:
    return InputSource(author.multipart(name))


def form(name: str) -> InputSource:
    return InputSource(author.form(name))


def response_header(
    name: str, *, value: str | None = None, field: FieldInfo | None = None
) -> ResponseHeader:
    if field is not None:
        field.reference()
    return ResponseHeader(
        author.response_header(name, value=value, field=None if field is None else field.name),
        field,
    )


def respond(
    status: int, *representations: Representation, headers: tuple[ResponseHeader, ...] = ()
) -> Response:
    return Response(
        author.respond(
            int(status) if isinstance(status, HTTPStatus) else status,
            *(item.raw for item in representations),
            headers=tuple(item.raw for item in headers),
        ),
        tuple(item.field for item in headers if item.field is not None),
    )


class WebSocket:
    def __init__(self, path: str) -> None:
        self.raw = author.websocket(path)


class Rpc:
    def __init__(self, method: str | None = None) -> None:
        self.raw = author.rpc(method)


@dataclass(frozen=True)
class Interval:
    seconds: int


@dataclass(frozen=True)
class Daily:
    hour: int
    minute: int = 0
    time_zone: str = "UTC"


class Schedule:
    def __init__(self, value: Interval | Daily) -> None:
        state: DailyScheduleState | IntervalScheduleState
        if isinstance(value, Interval):
            state = author.interval(value.seconds)
        else:
            state = author.daily(value.hour, value.minute, value.time_zone)
        self.raw = author.schedule(state)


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
        self.raw = author.http(method, path)
        self.owner: OperationPortRefState | None = None
        self.attached: author.OperationDeclaration | None = None

    def ensure_mutable(self) -> None:
        if self.attached is not None:
            raise author.AuthoringError(
                "An attached HTTP facet cannot be mutated; build a new facet"
            )

    def claim(self, port: OperationPortRefState) -> None:
        self.ensure_mutable()
        if self.owner is not None and self.owner.operation != port.operation:
            raise author.AuthoringError("HTTP ports must belong to the same operation")
        self.owner = port
        if self.attached is not None and port.operation != self.attached.ref():
            raise author.AuthoringError("HTTP binding belongs to a different operation")

    def input(self, port: InputPort[S] | InputField[T], source: InputSource) -> Http:
        require_input(port)
        self.claim(port.port if isinstance(port, InputField) else port.ref)
        self.raw.input(port.port if isinstance(port, InputField) else port.ref, source.raw)
        return self

    def failure(self, value: Failure, *, status: int) -> Http:
        self.ensure_mutable()
        self.raw.failure(value.ref, int(status) if isinstance(status, HTTPStatus) else status)
        return self

    def output(self, port: OutputPort[S] | ValueOutput[T], response: Response) -> Http:
        require_output(port)
        if response.fields and (
            isinstance(port, ValueOutput)
            or any(field.owner is not port.schema for field in response.fields)
        ):
            raise author.AuthoringError(
                "Response header field belongs to a different output schema"
            )
        self.claim(port.ref)
        self.raw.output(port.ref, response.raw)
        return self

    def attach(self, operation: author.OperationDeclaration) -> None:
        if (self.owner is not None and self.owner.operation != operation.ref()) or (
            self.attached is not None and self.attached is not operation
        ):
            raise author.AuthoringError("HTTP binding belongs to a different operation")
        self.attached = operation
        operation.facets(http=self.raw)


@dataclass(frozen=True, kw_only=True)
class OperationFacets:
    http: Http | None = None
    websocket: WebSocket | None = None
    rpc: Rpc | None = None
    schedule: Schedule | None = None


def require_input(value: object) -> None:
    if not isinstance(value, (InputPort, InputField)):
        raise author.AuthoringError("HTTP input requires an input port")


def require_output(value: object) -> None:
    if not isinstance(value, (OutputPort, ValueOutput)):
        raise author.AuthoringError("HTTP output requires an output port")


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
