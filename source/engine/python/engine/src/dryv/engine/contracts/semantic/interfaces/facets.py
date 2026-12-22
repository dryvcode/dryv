from __future__ import annotations

from typing import Annotated, ClassVar, Literal, TypeAlias
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator, model_validator

from dryv.engine.contracts.semantic.foundation.common import ContractModel, RoledMetadata
from dryv.engine.contracts.semantic.foundation.refs import FailureRef, OperationPortRef, PolicyRef
from dryv.engine.contracts.semantic.foundation.roles import OPERATION_ROLES
from dryv.engine.contracts.semantic.foundation.usage import Duration

HttpMethod: TypeAlias = Literal[
    "GET",
    "POST",
    "PUT",
    "PATCH",
    "DELETE",
    "HEAD",
    "OPTIONS",
    "TRACE",
]
RepresentationKind: TypeAlias = Literal[
    "json",
    "xml",
    "csv",
    "text",
    "bytes",
    "event-stream",
    "json-lines",
    "json-seq",
    "problem",
]


class Representation(ContractModel):
    kind: RepresentationKind
    media_type: str | None = Field(default=None, min_length=1)


class PathInput(ContractModel):
    kind: Literal["path"] = "path"
    name: str = Field(min_length=1)
    # A sensitive value is allowed in the address only when this says so.
    exposed: Literal[True] | None = None
    # The policy that confirms this address value is the caller's to use: the operation must pass
    # it, and it requires the bound input field. A failed check answers like a missing record.
    confirmed_by: PolicyRef | None = None


class QueryInput(ContractModel):
    kind: Literal["query"] = "query"
    name: str = Field(min_length=1)
    # A sensitive value is allowed in the address only when this says so.
    exposed: Literal[True] | None = None


class QueryObjectInput(ContractModel):
    """Bind one structured Operation input to the HTTP query parameter object."""

    kind: Literal["query-object"] = "query-object"
    exposed: Literal[True] | None = None


class HeaderInput(ContractModel):
    kind: Literal["header"] = "header"
    name: str = Field(min_length=1)


class CookieInput(ContractModel):
    kind: Literal["cookie"] = "cookie"
    name: str = Field(min_length=1)


class BodyInput(ContractModel):
    kind: Literal["body"] = "body"
    representation: Representation = Field(default_factory=lambda: Representation(kind="json"))


class PreconditionInput(ContractModel):
    """The `If-Match` request header: the caller names the revision it expects, and a different
    current one answers 412. Bound to one optional string field of the operation input."""

    kind: Literal["precondition"] = "precondition"


class MultipartInput(ContractModel):
    kind: Literal["multipart"] = "multipart"
    name: str = Field(min_length=1)


class FormInput(ContractModel):
    kind: Literal["form"] = "form"
    name: str = Field(min_length=1)


HttpInput: TypeAlias = Annotated[
    PathInput
    | QueryInput
    | QueryObjectInput
    | HeaderInput
    | CookieInput
    | PreconditionInput
    | BodyInput
    | MultipartInput
    | FormInput,
    Field(discriminator="kind"),
]


class HttpInputBinding(ContractModel):
    port: OperationPortRef
    source: HttpInput

    @model_validator(mode="after")
    def whole_value(self) -> HttpInputBinding:
        if self.port.path:
            raise ValueError("an HTTP binding places a whole input, not a nested field")
        return self


class HttpResponseHeader(ContractModel):
    """A response header: a fixed `value`, or the `field` of the output schema that supplies it."""

    name: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9-]*$")
    value: str | None = Field(default=None, min_length=1)
    field: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def value_xor_field(self) -> HttpResponseHeader:
        if (self.value is None) == (self.field is None):
            raise ValueError("a response header names exactly one of value and field")
        return self


class HttpFile(ContractModel):
    """A download: the answer is the bytes of a file field, not a body of representations."""

    # The required file field of the output schema that holds the bytes.
    content: str = Field(min_length=1)
    # Optional required string fields of the output schema: the suggested name and the media type.
    file_name: str | None = Field(default=None, min_length=1)
    content_type: str | None = Field(default=None, min_length=1)


class HttpOutput(ContractModel):
    """An empty `representations` list sends no body: the result is not sent."""

    status: int = Field(default=200, ge=100, le=599)
    representations: list[Representation] = Field(
        default_factory=lambda: [Representation(kind="json")]
    )
    headers: list[HttpResponseHeader] = Field(default_factory=list)
    # The required string output field sent as the `ETag`; a read whose `If-None-Match` matches
    # it answers 304 with no body.
    entity_tag: str | None = Field(default=None, min_length=1)
    # Where the next page's cursor travels: in the body (default) or as the `Link: rel=next`
    # header, which then leaves the cursor field out of the body.
    paging: Literal["body", "link-header"] | None = None
    # A file download; the response then has no representations.
    file: HttpFile | None = None
    # Optional output fields that are never written to the response body.
    exclude: list[str] = Field(default_factory=list)


class HttpOutputBinding(ContractModel):
    port: OperationPortRef
    response: HttpOutput
    # The member of the operation's union output this answer is for. An operation that answers
    # differently by outcome binds its output once per member, and every member is answered.
    member: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def whole_value(self) -> HttpOutputBinding:
        if self.port.path:
            raise ValueError("an HTTP binding places a whole output, not a nested field")
        return self


class HttpFailure(ContractModel):
    failure: FailureRef
    status: int = Field(ge=100, le=599)
    representation: Representation | None = None


class HttpCredential(ContractModel):
    """A proof a caller presents over HTTP. A cookie is always HTTP-only and secure."""

    kind: Literal["cookie", "bearer"]
    name: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]+$")
    max_age: int | None = Field(default=None, gt=0)
    same_site: Literal["lax", "strict", "none"] | None = None

    @model_validator(mode="after")
    def cookie_shape(self) -> HttpCredential:
        if self.kind == "cookie" and self.name is None:
            raise ValueError("a cookie credential has a name")
        if self.kind == "bearer" and (self.name or self.max_age or self.same_site):
            raise ValueError("a bearer credential has no cookie settings")
        return self


class HttpCredentialIssue(ContractModel):
    """The output field whose value becomes the cookie; it is never in the response body."""

    cookie: HttpCredential
    field: str = Field(min_length=1)


class QueryStyle(ContractModel):
    """How the query string carries arrays, objects and dates. Unset means the default."""

    # repeat: `a=1&a=2` (default); comma: `a=1,2`; brackets: `a[]=1&a[]=2`.
    arrays: Literal["repeat", "comma", "brackets"] | None = None
    # flat: one parameter per top-level field (default); deep: `filter[name]=x`.
    objects: Literal["flat", "deep"] | None = None
    # iso: ISO-8601 text (default); epoch: whole seconds since 1970.
    dates: Literal["iso", "epoch"] | None = None


class HttpFacet(RoledMetadata):
    """How an Operation is reachable over HTTP."""

    # A facet describes an operation, so it takes the operation's role words.
    role_words: ClassVar[frozenset[str]] = OPERATION_ROLES

    description: str | None = None
    method: HttpMethod
    path: str = Field(min_length=1)
    inputs: list[HttpInputBinding] = Field(default_factory=list)
    outputs: list[HttpOutputBinding] = Field(default_factory=list)
    failures: list[HttpFailure] = Field(default_factory=list)
    # The proofs this route accepts; empty leaves it to the application.
    auth: list[HttpCredential] = Field(default_factory=list)
    issue: list[HttpCredentialIssue] = Field(default_factory=list)
    clear: list[HttpCredential] = Field(default_factory=list)
    # Cookie requests that change something are checked for their origin unless this is "any".
    origin: Literal["any"] | None = None
    # How the query string is encoded; unset means the defaults.
    query_style: QueryStyle | None = None


class WebSocketPathInput(ContractModel):
    kind: Literal["path"]
    name: str = Field(min_length=1)


class WebSocketOpeningInput(ContractModel):
    kind: Literal["opening"]


WebSocketInput: TypeAlias = Annotated[
    WebSocketPathInput | WebSocketOpeningInput, Field(discriminator="kind")
]


class WebSocketInputBinding(ContractModel):
    port: OperationPortRef
    source: WebSocketInput

    @model_validator(mode="after")
    def whole_value(self) -> WebSocketInputBinding:
        if self.port.path:
            raise ValueError("a WebSocket binding places a whole input, not a nested field")
        return self


class WebSocketFacet(RoledMetadata):
    """Operation-owned WebSocket reachability.

    Event emission/listening stays on Operation/Event rather than being duplicated here.
    """

    # A facet describes an operation, so it takes the operation's role words.
    role_words: ClassVar[frozenset[str]] = OPERATION_ROLES

    description: str | None = None
    path: str = Field(min_length=1)
    # Where each non-streamed input comes from. A `{name}` in the path is bound by a path input;
    # the rest arrive in the one typed opening message, before any streamed data flows.
    inputs: list[WebSocketInputBinding] = Field(default_factory=list)
    # How often access is checked again while the connection is open. Omission checks once, when
    # the connection opens, so a revoked permission would not close it.
    recheck: Duration | None = None


RPC_METHOD_PATTERN = r"^[A-Za-z][A-Za-z0-9_-]*(\.[A-Za-z][A-Za-z0-9_-]*)*$"


class RpcFacet(RoledMetadata):
    """Operation-owned JSON-RPC reachability.

    The Operation's input is the call params, its output the result, its failures the error cases and the Events it
    emits the notifications. The facet only names the method. Without `method`, the method is
    `<feature>.<operation>` (the Operation's feature name and its own name). A method must not start with `rpc.`, which
    JSON-RPC reserves. Framing and transport are a pack concern, not part of the facet.
    """

    # A facet describes an operation, so it takes the operation's role words.
    role_words: ClassVar[frozenset[str]] = OPERATION_ROLES

    description: str | None = None
    method: str | None = Field(default=None, pattern=RPC_METHOD_PATTERN)


class IntervalSchedule(ContractModel):
    kind: Literal["interval"] = "interval"
    every: Duration


class DailySchedule(ContractModel):
    kind: Literal["daily"] = "daily"
    hour: int = Field(ge=0, le=23)
    minute: int = Field(default=0, ge=0, le=59)
    time_zone: str = Field(default="UTC", min_length=1)
    # A local time that does not exist that day (clocks go forward): run right after the gap, or
    # skip the day. Omission means after.
    skipped: Literal["after", "skip"] | None = None
    # A local time that happens twice (clocks go back): run on the first, the second or both.
    # Omission means first.
    repeated: Literal["first", "second", "both"] | None = None

    @field_validator("time_zone")
    @classmethod
    def validate_time_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"unknown IANA timezone {value!r}") from exc
        return value


Schedule: TypeAlias = Annotated[
    IntervalSchedule | DailySchedule,
    Field(discriminator="kind"),
]


class ScheduleFacet(RoledMetadata):
    """Invokes an Operation on a schedule."""

    # A facet describes an operation, so it takes the operation's role words.
    role_words: ClassVar[frozenset[str]] = OPERATION_ROLES

    description: str | None = None
    schedule: Schedule
    # Who runs it. system: a trusted system identity, never a caller. An operation that reaches
    # across owners requires it.
    authority: Literal["system"] | None = None
    # When a run starts before the last one ended: skip it, queue it behind, or run both. Allowing
    # overlap requires replay protection so the work is idempotent.
    overlap: Literal["skip", "queue", "allow"] | None = None
    # Runs the scheduler missed while it was down: drop them, run each, or run once for all.
    missed: Literal["skip", "catch-up", "merge"] | None = None
    # Most records one run may visit. Required when the operation reaches across owners.
    batch: int | None = Field(default=None, gt=0)


class OperationFacets(ContractModel):
    """Operation reachability, at most one facet per kind (decision 0012)."""

    http: HttpFacet | None = None
    websocket: WebSocketFacet | None = None
    rpc: RpcFacet | None = None
    schedule: ScheduleFacet | None = None
