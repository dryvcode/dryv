"""Behavior: policies, failures, events, operations, execution facts and facets."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from enum import Enum
from typing import TYPE_CHECKING, Literal, Protocol, get_args

from dryv.author.contracts import (
    AccessState,
    CacheState,
    DailyScheduleState,
    DatabaseFailureState,
    DeclRef,
    DurationState,
    EventDelivery,
    EventEmissionState,
    EventRole,
    EventState,
    ExecutionState,
    ExecutionValueState,
    FailureState,
    HttpCredentialIssueState,
    HttpCredentialState,
    HttpFacetState,
    HttpFailureState,
    HttpFileState,
    HttpInputBindingState,
    HttpInputState,
    HttpOutputBindingState,
    HttpOutputState,
    HttpResponseHeaderState,
    IdempotencyState,
    IntervalScheduleState,
    LiveDeliveryState,
    MutationState,
    NoteState,
    OperationCheckState,
    OperationEffectsState,
    OperationFacetsState,
    OperationFailureFieldState,
    OperationListenerState,
    OperationPagingState,
    OperationPortRefState,
    OperationQueryState,
    OperationScopeBindingState,
    OperationScopeState,
    OperationState,
    PolicyContextState,
    PolicyEitherState,
    PolicyProvidedValueState,
    PolicyRole,
    PolicyState,
    QueryEnvelopeMember,
    QueryInputBindingState,
    QueryPolicyBindingState,
    QueryStyleState,
    RateLimitState,
    RepresentationState,
    RequiredState,
    RetryState,
    RpcFacetState,
    ScheduleFacetState,
    SchemaFieldRefState,
    StoreReferenceState,
    StreamLimitsState,
    StreamResumeState,
    TrustedKeyState,
    TypeExpressionState,
    ValuePortState,
    WebSocketFacetState,
    WebSocketInputBindingState,
    WebSocketOpeningInputState,
    WebSocketPathInputState,
    WorkflowListenerState,
)
from dryv.author.contracts.behavior.operation import BackgroundJobState
from dryv.author.contracts.foundation.roles import CostRole
from dryv.author.modules.behavior.failure_profile import FailureProfile, merge_failure_mappings
from dryv.author.modules.foundation.core import (
    AuthoringError,
    Declaration,
    MetadataMixin,
    OperationPorts,
    Ref,
    as_decl_ref,
    require_text,
)
from dryv.author.modules.foundation.properties import VALUE_KINDS, TypeParameter, input_expression
from dryv.author.modules.persistence.persistence import MutationDeclaration


class ExecutionSetting(Protocol):
    """A reusable value that refines an operation's execution without being consumed."""

    def apply(self, operation: OperationDeclaration) -> OperationDeclaration: ...


class NamedPort:
    """A value port with a canonical name: ``port("user", schemas.User)``."""

    def __init__(self, name: str, value: Ref) -> None:
        self.name = require_text(name, "port name")
        self.value = value


def port(name: str, value: Ref) -> NamedPort:
    return NamedPort(name, value)


PortInput = Ref | NamedPort


def port_states(
    values: tuple[PortInput, ...], named: Mapping[str, Ref], field: str
) -> tuple[ValuePortState, ...]:
    ports = [
        ValuePortState(as_decl_ref(value.value, VALUE_KINDS, field), value.name)
        if isinstance(value, NamedPort)
        else ValuePortState(as_decl_ref(value, VALUE_KINDS, field))
        for value in values
    ]
    ports.extend(
        ValuePortState(as_decl_ref(value, VALUE_KINDS, field), name)
        for name, value in named.items()
    )
    return tuple(ports)


# --------------------------------------------------------------------------------------
# Durations
# --------------------------------------------------------------------------------------

DurationInput = DurationState | int


def retry_state(
    max_attempts: int,
    backoff: DurationInput | None,
    *,
    growth: Literal["fixed", "exponential"] | None = None,
    ceiling: DurationInput | None = None,
    deadline: Literal["attempt", "call"] | None = None,
) -> RetryState:
    """Validate what is knowable here; the Engine still checks the operation as a whole."""
    if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or max_attempts < 1:
        raise AuthoringError("retry max_attempts must be >= 1")
    if growth not in (None, "fixed", "exponential"):
        raise AuthoringError("retry growth is 'fixed' or 'exponential'")
    if deadline not in (None, "attempt", "call"):
        raise AuthoringError("retry deadline is 'attempt' or 'call'")
    delay = None if backoff is None else _duration(backoff, "retry backoff")
    cap = None if ceiling is None else _duration(ceiling, "retry ceiling")
    if (growth is not None or cap is not None) and delay is None:
        raise AuthoringError("retry growth and ceiling need a backoff")
    if growth == "exponential" and max_attempts < 3:
        raise AuthoringError("exponential retry growth needs at least three attempts")
    if cap is not None and delay is not None and cap.seconds < delay.seconds:
        raise AuthoringError("retry ceiling cannot be shorter than the backoff")
    return RetryState(
        max_attempts=max_attempts, backoff=delay, growth=growth, ceiling=cap, deadline=deadline
    )


def stream_limits_state(
    *,
    message_bytes: int | None = None,
    messages: int | None = None,
    idle: DurationInput | None = None,
    buffer: int | None = None,
    pressure: Literal["wait", "fail"] | None = None,
    half_close: Literal["allowed", "refused"] | None = None,
    partial: Literal["failure", "end"] | None = None,
    resume: Literal["reopen"] | tuple[Literal["cursor"], str] | None = None,
) -> StreamLimitsState:
    """Bounds and endings of a stream; every field is optional, none is inferred."""
    for name, count in (
        ("message_bytes", message_bytes),
        ("messages", messages),
        ("buffer", buffer),
    ):
        if count is not None and (
            isinstance(count, bool) or not isinstance(count, int) or count < 1
        ):
            raise AuthoringError(f"stream {name} must be a positive integer")
    if pressure not in (None, "wait", "fail"):
        raise AuthoringError("stream pressure is 'wait' or 'fail'")
    if pressure is not None and buffer is None:
        raise AuthoringError("stream pressure needs a buffer")
    if half_close not in (None, "allowed", "refused"):
        raise AuthoringError("stream half_close is 'allowed' or 'refused'")
    if partial not in (None, "failure", "end"):
        raise AuthoringError("stream partial is 'failure' or 'end'")
    resume_state: StreamResumeState | None
    if resume is None:
        resume_state = None
    elif resume == "reopen":
        resume_state = StreamResumeState(kind="reopen")
    elif isinstance(resume, tuple) and len(resume) == 2 and resume[0] == "cursor":
        resume_state = StreamResumeState(
            kind="cursor", cursor=require_text(resume[1], "cursor input")
        )
    else:
        raise AuthoringError("stream resume is 'reopen' or ('cursor', input_name)")
    return StreamLimitsState(
        message_bytes=message_bytes,
        messages=messages,
        idle=None if idle is None else _duration(idle, "stream idle"),
        buffer=buffer,
        pressure=pressure,
        half_close=half_close,
        partial=partial,
        resume=resume_state,
    )


UnknownProperties = Literal["reject", "strip", "keep"]


def unknown_choice(policy: UnknownProperties) -> UnknownProperties:
    if policy not in ("reject", "strip", "keep"):
        raise AuthoringError("unknown properties are reject, strip or keep")
    return policy


def rate_limit_state(
    limit: int, window: DurationInput, key: TrustedKeyState | OperationPortRefState
) -> RateLimitState:
    """One counter per operation and key value; no key is inferred."""

    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        raise AuthoringError("rate limit must be a positive integer")
    if not isinstance(key, TrustedKeyState | OperationPortRefState):
        raise AuthoringError("a rate limit key is an operation input or trusted(name)")
    return RateLimitState(limit, _duration(window, "rate limit window"), key)


def add_rate_limit(
    limits: tuple[RateLimitState, ...], limit: RateLimitState
) -> tuple[RateLimitState, ...]:
    if any(item.key == limit.key and item.window == limit.window for item in limits):
        raise AuthoringError("declare one rate limit for a given key and window")
    return (*limits, limit)


def _duration(value: DurationInput, field: str) -> DurationState:
    seconds_value = value if isinstance(value, int) else value.seconds
    if isinstance(seconds_value, bool) or not isinstance(seconds_value, int) or seconds_value <= 0:
        raise AuthoringError(f"{field} must be a positive integer number of seconds")
    return DurationState(seconds_value)


def seconds(value: int) -> DurationState:
    return _duration(value, "seconds")


def minutes(value: int) -> DurationState:
    return _duration(value * 60, "minutes")


def hours(value: int) -> DurationState:
    return _duration(value * 3600, "hours")


# --------------------------------------------------------------------------------------
# Policies, failures, events
# --------------------------------------------------------------------------------------

_POLICY = frozenset({"policy"})


class PolicyDeclaration(Declaration, MetadataMixin):
    def __init__(self, *, description: str | None = None) -> None:
        super().__init__("policy")
        self._role: PolicyRole | None = None
        self._description = description
        self._custom = False
        self._requires: dict[str, DeclRef] | None = None
        self._provides: dict[str, DeclRef] | None = None
        self._rule: DeclRef | None = None
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []

    def description(self, value: str) -> PolicyDeclaration:
        self._description = require_text(value, "policy description")
        return self

    def requires(self, values: Mapping[str, Ref]) -> PolicyDeclaration:
        self._requires = _value_map(values, "policy requires")
        return self

    def provides(self, values: Mapping[str, Ref]) -> PolicyDeclaration:
        self._provides = _value_map(values, "policy provides")
        return self

    def rule(self, value: Ref) -> PolicyDeclaration:
        self._rule = as_decl_ref(value, frozenset({"expression"}), "policy rule")
        return self

    def custom(self) -> PolicyDeclaration:
        self._custom = True
        return self

    def role(self, value: PolicyRole) -> PolicyDeclaration:
        self._role = value
        return self

    def to_state(self) -> PolicyState:
        context = (
            None
            if self._requires is None and self._provides is None
            else PolicyContextState(requires=self._requires, provides=self._provides)
        )
        return PolicyState(
            custom=True if self._custom else None,
            role=self._role,
            group=self._owner_group(),
            feature=self._owner_feature(),
            tags=self._metadata_tags(),
            roles=self._metadata_roles(),
            notes=self._metadata_explanations(),
            description=self._description,
            context=context,
            rule=self._rule,
        )


def _value_map(values: Mapping[str, Ref], field: str) -> dict[str, DeclRef]:
    return {
        require_text(name, f"{field} name"): as_decl_ref(value, VALUE_KINDS, field)
        for name, value in sorted(values.items())
    }


def policy(*, description: str | None = None) -> PolicyDeclaration:
    return PolicyDeclaration(description=description)


class FailureDeclaration(Declaration, MetadataMixin):
    def __init__(self, code: str) -> None:
        super().__init__("failure")
        self._code = require_text(code, "failure code")
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []
        self._description: str | None = None
        self._payload: TypeExpressionState | None = None

    def description(self, value: str) -> FailureDeclaration:
        self._description = require_text(value, "failure description")
        return self

    def payload(self, value: Ref | TypeParameter | TypeExpressionState) -> FailureDeclaration:
        self._payload = (
            input_expression(value)
            if isinstance(value, (Ref, Declaration, TypeParameter))
            else value
        )
        return self

    def to_state(self) -> FailureState:
        return FailureState(
            tags=self._metadata_tags(),
            roles=self._metadata_roles(),
            notes=self._metadata_explanations(),
            code=self._code,
            group=self._owner_group(),
            feature=self._owner_feature(),
            description=self._description,
            payload=self._payload,
        )


def failure(code: str) -> FailureDeclaration:
    return FailureDeclaration(code)


class EventDeclaration(Declaration, MetadataMixin):
    def __init__(self) -> None:
        super().__init__("event")
        self._role: EventRole | None = None
        self._delivery: EventDelivery | None = None
        self._live: LiveDeliveryState | None = None
        self._description: str | None = None
        self._payload: DeclRef | None = None
        self._listeners: tuple[OperationListenerState | WorkflowListenerState, ...] = ()
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []

    def description(self, value: str) -> EventDeclaration:
        self._description = require_text(value, "event description")
        return self

    def payload(self, value: Ref) -> EventDeclaration:
        self._payload = as_decl_ref(value, VALUE_KINDS, "event payload")
        return self

    def delivery(self, value: EventDelivery) -> EventDeclaration:
        self._delivery = event_delivery(value)
        return self

    def live(
        self, path: str, *policies: Ref | tuple[Ref, ...], across: bool = False
    ) -> EventDeclaration:
        if not policies:
            raise AuthoringError("Live delivery names the policies a subscriber must pass")
        self._live = LiveDeliveryState(
            path=require_text(path, "live delivery path"),
            policies=tuple(
                PolicyEitherState(
                    either=tuple(as_decl_ref(v, _POLICY, "live policy") for v in value)
                )
                if isinstance(value, tuple)
                else as_decl_ref(value, _POLICY, "live policy")
                for value in policies
            ),
            across=True if across else None,
        )
        return self

    def live_scope(self, binding: OperationScopeBindingState) -> EventDeclaration:
        if self._live is None:
            raise AuthoringError("Declare live delivery before its scope")
        bindings = () if self._live.scope is None else self._live.scope.bindings
        self._live = replace(self._live, scope=OperationScopeState(bindings=(*bindings, binding)))
        return self

    def listeners(self, *values: Ref | Declaration) -> EventDeclaration:
        listeners: list[OperationListenerState | WorkflowListenerState] = []
        for value in values:
            ref = as_decl_ref(value, frozenset({"operation", "workflow"}), "event listener")
            listeners.append(
                OperationListenerState(ref)
                if ref.kind == "operation"
                else WorkflowListenerState(ref)
            )
        self._listeners = tuple(listeners)
        return self

    def listen(self, value: Ref | Declaration) -> EventDeclaration:
        earlier = self._listeners
        self.listeners(value)
        self._listeners = (*earlier, *self._listeners)
        return self

    def role(self, value: EventRole) -> EventDeclaration:
        self._role = value
        return self

    def to_state(self) -> EventState:
        return EventState(
            role=self._role,
            group=self._owner_group(),
            feature=self._owner_feature(),
            tags=self._metadata_tags(),
            roles=self._metadata_roles(),
            notes=self._metadata_explanations(),
            description=self._description,
            payload=self._payload,
            delivery=self._delivery,
            live=self._live,
            listeners=self._listeners,
        )


def event_delivery(value: EventDelivery) -> EventDelivery:
    if value not in get_args(EventDelivery):
        raise AuthoringError("Delivery is GUARANTEED or BEST")
    return value


def event() -> EventDeclaration:
    return EventDeclaration()


# --------------------------------------------------------------------------------------
# Facets
# --------------------------------------------------------------------------------------


def representation(kind: str, media_type: str | None = None) -> RepresentationState:
    return RepresentationState(
        kind=require_text(kind, "representation kind"), media_type=media_type
    )


def json(media_type: str | None = None) -> RepresentationState:
    return representation("json", media_type)


def xml(media_type: str | None = None) -> RepresentationState:
    return representation("xml", media_type)


def csv(media_type: str | None = None) -> RepresentationState:
    return representation("csv", media_type)


def text(media_type: str | None = None) -> RepresentationState:
    return representation("text", media_type)


def bytes_(media_type: str | None = None) -> RepresentationState:
    return representation("bytes", media_type)


def json_lines(media_type: str | None = None) -> RepresentationState:
    return representation("json-lines", media_type)


def json_seq(media_type: str | None = None) -> RepresentationState:
    return representation("json-seq", media_type)


def problem(media_type: str | None = None) -> RepresentationState:
    return representation("problem", media_type)


def event_stream(media_type: str | None = None) -> RepresentationState:
    return representation("event-stream", media_type)


def path(name: str, *, exposed: bool = False, confirmed_by: Ref | None = None) -> HttpInputState:
    """`exposed=True` allows a sensitive value here, for example an emailed link.

    `confirmed_by` names the policy that confirms the address value is the caller's to use.
    """
    return HttpInputState(
        kind="path",
        name=require_text(name, "path parameter"),
        exposed=exposed or None,
        confirmed_by=None
        if confirmed_by is None
        else as_decl_ref(confirmed_by, frozenset({"policy"}), "path confirmation"),
    )


def query(name: str, *, exposed: bool = False) -> HttpInputState:
    return HttpInputState(
        kind="query", name=require_text(name, "query parameter"), exposed=exposed or None
    )


def query_object(*, exposed: bool = False) -> HttpInputState:
    return HttpInputState(kind="query-object", exposed=exposed or None)


def header(name: str) -> HttpInputState:
    return HttpInputState(kind="header", name=require_text(name, "header name"))


def cookie(name: str) -> HttpInputState:
    return HttpInputState(kind="cookie", name=require_text(name, "cookie name"))


def precondition() -> HttpInputState:
    """The `If-Match` request header: the revision the caller expects."""
    return HttpInputState(kind="precondition")


def body(value: RepresentationState | None = None) -> HttpInputState:
    return HttpInputState(kind="body", representation=value or json())


def multipart(name: str) -> HttpInputState:
    return HttpInputState(kind="multipart", name=require_text(name, "multipart part"))


def form(name: str) -> HttpInputState:
    return HttpInputState(kind="form", name=require_text(name, "form field"))


def _status(value: int, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 100 <= value <= 599:
        raise AuthoringError(f"{field} must be between 100 and 599")
    return value


def response_header(
    name: str, *, value: str | None = None, field: str | None = None
) -> HttpResponseHeaderState:
    """A response header: a fixed `value`, or the `field` of the output schema that supplies it."""
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]*", name):
        raise AuthoringError("response header names are letters, digits and hyphens")
    if (value is None) == (field is None):
        raise AuthoringError("a response header names exactly one of value and field")
    return HttpResponseHeaderState(name, value, field)


def respond(
    status: int = 200,
    *representations: RepresentationState,
    headers: Sequence[HttpResponseHeaderState] = (),
    entity_tag: str | None = None,
    paging: Literal["body", "link-header"] | None = None,
    file: HttpFileState | None = None,
    exclude: Sequence[str] = (),
    body: bool = True,
) -> HttpOutputState:
    names = [item.name.lower() for item in headers]
    if len(set(names)) != len(names):
        raise AuthoringError("duplicate response header")
    return HttpOutputState(
        _status(status, "HTTP status"),
        (tuple(representations) or (json(),)) if body and file is None else (),
        tuple(headers),
        entity_tag,
        paging,
        file,
        tuple(exclude) or None,
    )


HttpMethod = Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "TRACE"]


if TYPE_CHECKING:
    from dryv.author.modules.composition.facets import HttpScope


class HttpFacet(MetadataMixin):
    def __init__(self, method: HttpMethod, path_value: str) -> None:
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []
        self._method: HttpMethod = method
        self._path = require_text(path_value, "HTTP path")
        self._description: str | None = None
        self._inputs: list[HttpInputBindingState] = []
        self._outputs: list[HttpOutputBindingState] = []
        self._failures: list[HttpFailureState] = []
        self._auth: tuple[HttpCredentialState, ...] = ()
        self._issue: list[HttpCredentialIssueState] = []
        self._clear: list[HttpCredentialState] = []
        self._origin: Literal["any"] | None = None
        self._query_style: QueryStyleState | None = None

    def auth(self, *values: HttpCredentialState) -> HttpFacet:
        self._auth = values
        return self

    def issue(self, cookie_value: HttpCredentialState, field: str) -> HttpFacet:
        self._issue.append(
            HttpCredentialIssueState(cookie_value, require_text(field, "issued field"))
        )
        return self

    def clear(self, cookie_value: HttpCredentialState) -> HttpFacet:
        self._clear.append(cookie_value)
        return self

    def for_snapshot(self) -> HttpFacet:
        """Keep resolved bindings local to one snapshot of an app."""
        from copy import copy

        result = copy(self)
        result._inputs = self._inputs.copy()
        result._outputs = self._outputs.copy()
        result._issue = self._issue.copy()
        return result

    def query_style(self, value: QueryStyleState) -> HttpFacet:
        self._query_style = value
        return self

    def any_origin(self) -> HttpFacet:
        self._origin = "any"
        return self

    @property
    def method(self) -> HttpMethod:
        return self._method

    @property
    def path(self) -> str:
        return self._path

    def description(self, value: str) -> HttpFacet:
        self._description = require_text(value, "HTTP facet description")
        return self

    def input(self, port: OperationPortRefState, source: HttpInputState) -> HttpFacet:
        self._inputs.append(HttpInputBindingState(port, source))
        return self

    def output(
        self,
        port: OperationPortRefState,
        response: HttpOutputState | None = None,
        member: str | None = None,
    ) -> HttpFacet:
        self._outputs.append(HttpOutputBindingState(port, response or respond(), member))
        return self

    def failure(
        self, value: Ref, status: int, representation_value: RepresentationState | None = None
    ) -> HttpFacet:
        self._failures.append(
            HttpFailureState(
                failure=as_decl_ref(value, frozenset({"failure"}), "HTTP failure"),
                status=_status(status, "HTTP failure status"),
                representation=representation_value,
            )
        )
        return self

    def to_state(self) -> HttpFacetState:
        return HttpFacetState(
            method=self._method,
            path=self._path,
            description=self._description,
            tags=self._metadata_tags(),
            roles=self._metadata_roles(),
            notes=self._metadata_explanations(),
            inputs=tuple(self._inputs),
            outputs=tuple(self._outputs),
            failures=tuple(self._failures),
            auth=self._auth or None,
            issue=tuple(self._issue) or None,
            clear=tuple(self._clear) or None,
            origin=self._origin,
            query_style=self._query_style,
        )


def http(method: HttpMethod, path_value: str) -> HttpFacet:
    return HttpFacet(method, path_value)


class WebSocketFacet(MetadataMixin):
    def __init__(self, path_value: str) -> None:
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []
        self._path = require_text(path_value, "WebSocket path")
        self._description: str | None = None
        self._inputs: list[WebSocketInputBindingState] = []
        self._recheck: DurationState | None = None

    def description(self, value: str) -> WebSocketFacet:
        self._description = require_text(value, "WebSocket facet description")
        return self

    def input(
        self,
        port: OperationPortRefState,
        *,
        path: str | None = None,
        opening: bool = False,
    ) -> WebSocketFacet:
        """Place a non-streamed input before data flows: from a `{name}` of the route, or from
        the one typed opening message the caller sends first."""
        if (path is None) == (not opening):
            raise AuthoringError("a WebSocket input comes from `path=` or `opening=True`")
        if port.direction != "input":
            raise AuthoringError("a WebSocket binding places an operation input")
        if any(item.port == port for item in self._inputs):
            raise AuthoringError("a WebSocket input is placed once")
        source = (
            WebSocketOpeningInputState()
            if path is None
            else WebSocketPathInputState(require_text(path, "WebSocket path input"))
        )
        self._inputs.append(WebSocketInputBindingState(port, source))
        return self

    def recheck(self, every: DurationInput) -> WebSocketFacet:
        """Authorize again at this interval while the connection stays open."""
        self._recheck = _duration(every, "WebSocket recheck")
        return self

    def to_state(self) -> WebSocketFacetState:
        return WebSocketFacetState(
            path=self._path,
            inputs=tuple(self._inputs),
            recheck=self._recheck,
            description=self._description,
            tags=self._metadata_tags(),
            roles=self._metadata_roles(),
            notes=self._metadata_explanations(),
        )


def websocket(path_value: str) -> WebSocketFacet:
    return WebSocketFacet(path_value)


class Inherit(Enum):
    """The facet was not written, so a scope default may supply it."""

    INHERIT = "inherit"


def scope_rpc(facet: RpcFacet) -> RpcFacetState:
    """A scope's default: each operation keeps its derived method name."""

    state = facet.to_state()
    if state.method is not None:
        raise AuthoringError("A scope cannot name one method for all of its operations")
    return state


class RpcFacet(MetadataMixin):
    def __init__(self, method: str | None = None) -> None:
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []
        self._method = None if method is None else require_text(method, "rpc method")
        self._description: str | None = None

    def description(self, value: str) -> RpcFacet:
        self._description = require_text(value, "rpc facet description")
        return self

    def to_state(self) -> RpcFacetState:
        return RpcFacetState(
            method=self._method,
            description=self._description,
            tags=self._metadata_tags(),
            roles=self._metadata_roles(),
            notes=self._metadata_explanations(),
        )


def rpc(method: str | None = None) -> RpcFacet:
    """Expose an Operation over JSON-RPC. Without `method` it is `<feature>.<operation>`."""

    return RpcFacet(method)


def interval(every: DurationInput) -> IntervalScheduleState:
    return IntervalScheduleState(_duration(every, "schedule interval"))


def daily(
    hour: int,
    minute: int = 0,
    time_zone: str = "UTC",
    *,
    skipped: Literal["after", "skip"] | None = None,
    repeated: Literal["first", "second", "both"] | None = None,
) -> DailyScheduleState:
    if skipped not in (None, "after", "skip"):
        raise AuthoringError("a skipped local time runs 'after' the gap or is skipped ('skip')")
    if repeated not in (None, "first", "second", "both"):
        raise AuthoringError("a repeated local time runs 'first', 'second' or 'both'")
    if not 0 <= hour <= 23:
        raise AuthoringError("daily schedule hour must be 0-23")
    if not 0 <= minute <= 59:
        raise AuthoringError("daily schedule minute must be 0-59")
    return DailyScheduleState(
        hour=hour,
        minute=minute,
        time_zone=require_text(time_zone, "time zone"),
        skipped=skipped,
        repeated=repeated,
    )


_TIME_OF_DAY = re.compile(r"(\d{1,2}):(\d{2})")
_ZONE = re.compile(r"UTC|[A-Za-z]+(?:/[A-Za-z0-9_+\-]+)+")


def daily_at(
    at: str,
    zone: str = "UTC",
    *,
    skipped: Literal["after", "skip"] | None = None,
    repeated: Literal["first", "second", "both"] | None = None,
) -> DailyScheduleState:
    """`daily_at("03:00", "Africa/Nairobi")`: local clock time in a named IANA zone.

    The zone name, not a fixed offset, is kept so the scheduler can apply the local clock rules.
    """

    match = _TIME_OF_DAY.fullmatch(at.strip()) if isinstance(at, str) else None
    if match is None:
        raise AuthoringError("a daily time is written HH:MM, for example '03:00'")
    if zone != "UTC" and not _ZONE.fullmatch(zone):
        raise AuthoringError("a schedule zone is an IANA name such as 'Africa/Nairobi' or 'UTC'")
    return daily(int(match.group(1)), int(match.group(2)), zone, skipped=skipped, repeated=repeated)


class ScheduleFacet(MetadataMixin):
    def __init__(self, schedule: DailyScheduleState | IntervalScheduleState) -> None:
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []
        self._schedule = schedule
        self._description: str | None = None
        self._authority: Literal["system"] | None = None
        self._overlap: Literal["skip", "queue", "allow"] | None = None
        self._missed: Literal["skip", "catch-up", "merge"] | None = None
        self._batch: int | None = None

    def description(self, value: str) -> ScheduleFacet:
        self._description = require_text(value, "schedule facet description")
        return self

    def system(self) -> ScheduleFacet:
        """Run as a trusted system identity, never a caller; required with `across`."""
        self._authority = "system"
        return self

    def overlap(self, value: Literal["skip", "queue", "allow"]) -> ScheduleFacet:
        """A run that starts before the last ended; `allow` needs replay protection."""
        if value not in ("skip", "queue", "allow"):
            raise AuthoringError("schedule overlap is 'skip', 'queue' or 'allow'")
        self._overlap = value
        return self

    def missed(self, value: Literal["skip", "catch-up", "merge"]) -> ScheduleFacet:
        """Runs missed while the scheduler was down."""
        if value not in ("skip", "catch-up", "merge"):
            raise AuthoringError("schedule missed is 'skip', 'catch-up' or 'merge'")
        self._missed = value
        return self

    def batch(self, records: int) -> ScheduleFacet:
        """The most records one run visits; required with `across`."""
        if isinstance(records, bool) or not isinstance(records, int) or records < 1:
            raise AuthoringError("schedule batch must be a positive integer")
        self._batch = records
        return self

    def to_state(self) -> ScheduleFacetState:
        return ScheduleFacetState(
            schedule=self._schedule,
            authority=self._authority,
            overlap=self._overlap,
            missed=self._missed,
            batch=self._batch,
            description=self._description,
            tags=self._metadata_tags(),
            roles=self._metadata_roles(),
            notes=self._metadata_explanations(),
        )


def schedule(value: DailyScheduleState | IntervalScheduleState) -> ScheduleFacet:
    return ScheduleFacet(value)


# --------------------------------------------------------------------------------------
# Operations
# --------------------------------------------------------------------------------------

OperationRole = Literal[
    "create", "update", "delete", "detail", "list", "search", "validate", "transform", "action"
]


class OperationDeclaration(Declaration, MetadataMixin, OperationPorts):
    def __init__(self) -> None:
        super().__init__("operation")
        self._effects: OperationEffectsState | None = None
        self._paging: OperationPagingState | None = None
        self._owns: str | None = None
        self._owns_output: str | None = None
        self._failure_profiles: list[FailureProfile] = []
        self._description: str | None = None
        self._role: OperationRole | None = None
        self._inputs: tuple[ValuePortState, ...] = ()
        self._outputs: tuple[ValuePortState, ...] = ()
        self._input_streams: set[str | int] = set()
        self._output_stream = False
        self._output_array: Literal[True] | None = None
        self._query: OperationQueryState | None = None
        self._mutation: MutationState | None = None
        self._checks: tuple[OperationCheckState, ...] | None = None
        self._database_failures: tuple[DatabaseFailureState, ...] | None = None
        self._failures: tuple[DeclRef, ...] = ()
        self._emissions: tuple[EventEmissionState, ...] = ()
        self._emits: tuple[DeclRef, ...] = ()
        self._authenticated: bool | None = None
        self._policies: tuple[DeclRef | PolicyEitherState, ...] = ()
        self._scope: OperationScopeState | None = None
        self.owned_provider: DeclRef | None = None
        self._across: tuple[DeclRef, ...] | None = None
        self._job: BackgroundJobState | None = None
        self._mode: Literal["sync", "async"] = "sync"
        self._timeout: DurationState | None = None
        self._rate_limits: tuple[RateLimitState, ...] = ()
        self._unknown_properties: UnknownProperties | None = None
        self._failure_fields: list[OperationFailureFieldState] = []
        self._cache: CacheState | None = None
        self._transaction: RequiredState | None = None
        self._retry: RetryState | None = None
        self._expiry: DurationState | None = None
        self._stream: StreamLimitsState | None = None
        self._cost: Literal["cheap", "costly"] | None = None
        self._approval: tuple[OperationPortRefState, ...] | None = None
        self._idempotency: IdempotencyState | None = None
        self._audit: RequiredState | None = None
        self._invalidates: tuple[DeclRef, ...] = ()
        self._facets = OperationFacetsState()
        self.http_route_scope: HttpScope | None = None
        self.http_render: Callable[[HttpScope | None], HttpFacetState] | None = None
        self.rpc_excluded = False
        self._parent: DeclRef | None = None
        self._abstract = False
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []

    def base(self, parent: Ref | None, *, abstract: bool) -> None:
        """Record the one abstract parent and whether this operation is itself a base."""
        self._parent = (
            None
            if parent is None
            else as_decl_ref(parent, frozenset({"operation"}), "operation parent")
        )
        self._abstract = abstract

    def owns_output(self, name: str) -> OperationDeclaration:
        """The output field a handwritten body fills with the owner of what it creates."""
        self._owns_output = name
        return self

    def owns(self, name: str) -> OperationDeclaration:
        """The input field whose value owns the records this operation creates."""
        self._owns = name
        return self

    def paging(self, value: OperationPagingState) -> OperationDeclaration:
        """Page a handwritten list by its own input and output fields."""
        self._paging = value
        return self

    def effects(
        self,
        *,
        reads: tuple[str, ...] = (),
        writes: tuple[str, ...] = (),
        external: bool = False,
        transaction: Literal["participant", "forbidden"] = "forbidden",
    ) -> OperationDeclaration:
        if external and transaction == "participant":
            raise ValueError("Transaction participants cannot perform external effects")
        self._effects = OperationEffectsState(
            reads=tuple(StoreReferenceState(ref=f"#/stores/{name}") for name in sorted(set(reads))),
            writes=tuple(
                StoreReferenceState(ref=f"#/stores/{name}") for name in sorted(set(writes))
            ),
            external=external,
            transaction=transaction,
        )
        return self

    def description(self, value: str) -> OperationDeclaration:
        self._description = require_text(value, "operation description")
        return self

    def role(self, value: OperationRole) -> OperationDeclaration:
        self._role = value
        return self

    def inputs(self, *values: PortInput, **named: Ref) -> OperationDeclaration:
        """Ordered inputs; name them with ``port(...)`` or keyword arguments."""

        self._inputs = port_states(values, named, "operation input")
        return self

    def outputs(self, *values: PortInput, **named: Ref) -> OperationDeclaration:
        """Ordered outputs; name them with ``port(...)`` or keyword arguments."""

        self._outputs = port_states(values, named, "operation output")
        self._output_array = None
        return self

    def output_array(self, value: Ref) -> OperationDeclaration:
        self.outputs(value)
        self._output_array = True
        return self

    def query(
        self,
        query: Ref,
        *,
        parameters: Mapping[str, OperationPortRefState | PolicyProvidedValueState] | None = None,
        envelope: Mapping[str, QueryEnvelopeMember] | None = None,
        missing: Ref | None = None,
    ) -> OperationDeclaration:
        self._query = OperationQueryState(
            as_decl_ref(query, frozenset({"query"}), "operation query"),
            {
                name: QueryInputBindingState(source)
                if isinstance(source, OperationPortRefState)
                else QueryPolicyBindingState(source)
                for name, source in (parameters or {}).items()
            },
            None if envelope is None else dict(envelope),
            None
            if missing is None
            else as_decl_ref(missing, frozenset({"failure"}), "missing failure"),
        )
        return self

    def mutation(self, value: MutationDeclaration) -> OperationDeclaration:
        self._mutation = value.to_state()
        return self

    def check(self, rule: Ref, failure: Ref) -> OperationDeclaration:
        self._checks = (
            *(self._checks or ()),
            OperationCheckState(
                as_decl_ref(rule, frozenset({"expression"}), "operation check"),
                as_decl_ref(failure, frozenset({"failure"}), "check failure"),
            ),
        )
        return self

    def database_failures(self, *bindings: DatabaseFailureState) -> OperationDeclaration:
        self._database_failures = bindings
        return self

    def failures(self, *values: Ref) -> OperationDeclaration:
        self._failures = tuple(
            as_decl_ref(v, frozenset({"failure"}), "operation failure") for v in values
        )
        return self

    def emission(self, event: Ref, payload: ExecutionValueState) -> OperationDeclaration:
        reference = as_decl_ref(event, frozenset({"event"}), "emitted event")
        if reference not in self._emits:
            self._emits = (*self._emits, reference)
        self._emissions = (*self._emissions, EventEmissionState(reference, payload))
        return self

    def emits(self, *values: Ref) -> OperationDeclaration:
        self._emits = tuple(as_decl_ref(v, frozenset({"event"}), "emitted event") for v in values)
        return self

    def authenticated(self, value: bool = True) -> OperationDeclaration:
        if not isinstance(value, bool):
            raise AuthoringError("Authentication requires a boolean")
        self._authenticated = value
        return self

    def requires(self, *values: Ref | tuple[Ref, ...]) -> OperationDeclaration:
        """Add required policies. A tuple passes when any member passes."""
        self._policies += tuple(
            PolicyEitherState(
                either=tuple(as_decl_ref(v, _POLICY, "operation policy") for v in value)
            )
            if isinstance(value, tuple)
            else as_decl_ref(value, _POLICY, "operation policy")
            for value in values
        )
        return self

    def across(self, *schemas: Ref) -> OperationDeclaration:
        if not schemas:
            raise AuthoringError("across lists at least one owned schema")
        self._across = tuple(
            as_decl_ref(v, frozenset({"schema"}), "crossed schema") for v in schemas
        )
        return self

    def scope(self, *bindings: OperationScopeBindingState) -> OperationDeclaration:
        if not bindings:
            raise AuthoringError("operation scope requires at least one binding")
        if any(not binding.source.name.strip() for binding in bindings):
            raise AuthoringError("scope value name must not be empty")
        self._scope = OperationScopeState(bindings=tuple(bindings))
        return self

    def background(self) -> OperationDeclaration:
        self._job = BackgroundJobState()
        self._mode = "async"
        return self

    def mode(self, value: Literal["sync", "async"]) -> OperationDeclaration:
        self._mode = value
        return self

    def async_(self, value: bool = True) -> OperationDeclaration:
        self._mode = "async" if value else "sync"
        return self

    def timeout(self, value: DurationInput) -> OperationDeclaration:
        self._timeout = _duration(value, "operation timeout")
        return self

    def failure_field(self, failure: Ref, port: OperationPortRefState) -> OperationDeclaration:
        ref = as_decl_ref(failure, frozenset({"failure"}), "field failure")
        self._failure_fields.append(OperationFailureFieldState(ref, port))
        return self

    def unknown_properties(self, policy: UnknownProperties) -> OperationDeclaration:
        self._unknown_properties = unknown_choice(policy)
        return self

    def rate_limit(
        self,
        *,
        limit: int,
        window: DurationInput,
        key: TrustedKeyState | OperationPortRefState,
    ) -> OperationDeclaration:
        """Add a limit; every declared limit must pass."""
        self._rate_limits = add_rate_limit(self._rate_limits, rate_limit_state(limit, window, key))
        return self

    def cache(self, *, ttl: DurationInput, shared: bool = False) -> OperationDeclaration:
        if not isinstance(shared, bool):
            raise AuthoringError("cache sharing requires a boolean")
        self._cache = CacheState(_duration(ttl, "cache ttl"), shared=shared)
        return self

    def transactional(self, required: bool = True) -> OperationDeclaration:
        self._transaction = RequiredState(required)
        return self

    def retry(
        self,
        *,
        max_attempts: int,
        backoff: DurationInput | None = None,
        growth: Literal["fixed", "exponential"] | None = None,
        ceiling: DurationInput | None = None,
        deadline: Literal["attempt", "call"] | None = None,
    ) -> OperationDeclaration:
        self._retry = retry_state(
            max_attempts, backoff, growth=growth, ceiling=ceiling, deadline=deadline
        )
        return self

    def expiry(self, value: DurationInput) -> OperationDeclaration:
        """How long an approval decision stays valid; needs `confirm`."""
        self._expiry = _duration(value, "approval expiry")
        return self

    def stream_limits(
        self,
        *,
        message_bytes: int | None = None,
        messages: int | None = None,
        idle: DurationInput | None = None,
        buffer: int | None = None,
        pressure: Literal["wait", "fail"] | None = None,
        half_close: Literal["allowed", "refused"] | None = None,
        partial: Literal["failure", "end"] | None = None,
        resume: Literal["reopen"] | tuple[Literal["cursor"], str] | None = None,
    ) -> OperationDeclaration:
        """Bound and end a stream; the operation must stream an input or its output."""
        self._stream = stream_limits_state(
            message_bytes=message_bytes,
            messages=messages,
            idle=idle,
            buffer=buffer,
            pressure=pressure,
            half_close=half_close,
            partial=partial,
            resume=resume,
        )
        return self

    def cost(self, value: str | CostRole) -> OperationDeclaration:
        """A planning hint about the work one call does; never relaxes bounds or access."""
        hint = str(getattr(value, "value", value))
        super().cost(hint)  # keeps the role word packs already read
        self._cost = "costly" if hint == "costly" else "cheap"
        return self

    def confirm(self, *ports: OperationPortRefState) -> OperationDeclaration:
        if not ports:
            raise AuthoringError("Approval needs at least one input")
        if any(port.operation != self.ref() or port.direction != "input" for port in ports):
            raise AuthoringError("Approval needs this operation's own inputs")
        self._approval = (*(self._approval or ()), *ports)
        return self

    def idempotent_by(
        self,
        input_index: int | Literal["client"],
        *,
        boundary: PolicyProvidedValueState | Literal["caller"],
        retention: DurationInput,
    ) -> OperationDeclaration:
        self._idempotency = IdempotencyState(
            "client" if input_index == "client" else self.input(input_index),
            boundary,
            _duration(retention, "replay retention"),
        )
        return self

    def audit(self, required: bool = True) -> OperationDeclaration:
        self._audit = RequiredState(required)
        return self

    def streams(self, *ports: OperationPortRefState) -> OperationDeclaration:
        """The named inputs, or the output, are sequences that arrive over time."""
        for port in ports:
            if port.operation != self.ref():
                raise AuthoringError("A streamed port belongs to a different operation")
            if port.direction == "output":
                self._output_stream = True
            elif port.field is not None:
                self._input_streams.add(port.field)
            elif port.index is not None:
                self._input_streams.add(port.index)
            else:
                raise AuthoringError("Only a named input or the output can be a stream")
        return self

    def invalidates(self, *values: Ref) -> OperationDeclaration:
        self._invalidates = tuple(
            as_decl_ref(v, frozenset({"operation"}), "invalidated operation") for v in values
        )
        return self

    def facets(
        self,
        *,
        http: HttpFacet | None = None,
        websocket: WebSocketFacet | None = None,
        rpc: RpcFacet | None = None,
        schedule: ScheduleFacet | None = None,
    ) -> OperationDeclaration:
        """Operation reachability, at most one facet per kind (decision 0012)."""

        self._facets = OperationFacetsState(
            http=None if http is None else http.to_state(),
            websocket=None if websocket is None else websocket.to_state(),
            rpc=None if rpc is None else rpc.to_state(),
            schedule=None if schedule is None else schedule.to_state(),
        )
        return self

    def use(self, *settings: ExecutionSetting) -> OperationDeclaration:
        """Apply reusable execution settings (Retry, Timeout, Cache, Limit, Once) in order."""
        for setting in settings:
            setting.apply(self)
        return self

    def use_failures(self, *profiles: FailureProfile) -> OperationDeclaration:
        self._failure_profiles.extend(profiles)
        return self

    def to_state(self) -> OperationState:
        mutation = self._mutation
        inherited = (
            () if self._feature is None else self._feature._profiles_for(mutation is not None)
        )
        profiles = (*inherited, *self._failure_profiles)
        failures = self._failures
        facets = self._facets
        database = self._database_failures
        if profiles:
            database = (
                merge_failure_mappings(
                    [
                        mapping
                        for profile in profiles
                        for mapping in profile.database_mappings
                        if mutation is not None
                        and (mapping.field is None or mapping.field.schema == mutation.target)
                        and (mapping.kind == "referenced") == (mutation.kind == "delete")
                    ],
                    database or (),
                    lambda mapping: (mapping.kind, mapping.constraint, mapping.field),
                )
                or None
            )
            inferred = (
                self._query.missing if self._query else None,
                mutation.missing if mutation else None,
                *(check.failure for check in self._checks or ()),
                *(mapping.failure for mapping in database or ()),
            )
            failures = tuple(
                dict.fromkeys((*failures, *(ref for ref in inferred if ref is not None)))
            )
            if facets.http is not None:
                mappings = merge_failure_mappings(
                    [
                        mapping
                        for profile in profiles
                        for mapping in profile.http_mappings
                        if mapping.failure in failures
                    ],
                    facets.http.failures,
                    lambda mapping: mapping.failure,
                )
                facets = replace(facets, http=replace(facets.http, failures=mappings))
        if database:
            database = tuple(
                sorted(
                    database,
                    key=lambda mapping: (
                        -2 * int(mapping.constraint is not None) - int(mapping.field is not None)
                    ),
                )
            )
        return OperationState(
            cost=self._cost,
            paging=self._paging,
            owns=self._owns,
            owns_output=self._owns_output,
            group=self._owner_group(),
            feature=self._owner_feature(),
            extends=self._parent,
            abstract=True if self._abstract else None,
            tags=self._metadata_tags(),
            roles=self._metadata_roles(),
            notes=self._metadata_explanations(),
            description=self._description,
            role=self._role,
            inputs=tuple(
                replace(port, stream=True)
                if port.name in self._input_streams or index in self._input_streams
                else port
                for index, port in enumerate(self._inputs)
            ),
            outputs=self._outputs,
            output_stream=self._output_stream,
            failures=failures,
            failure_fields=tuple(self._failure_fields) or None,
            emits=self._emits,
            emissions=self._emissions or None,
            access=AccessState(
                authenticated=False if self._authenticated is None else self._authenticated,
                policies=self._policies,
            ),
            scope=self._scope,
            unknown_properties=self._unknown_properties,
            across=self._across,
            query=self._query,
            mutation=self._mutation,
            effects=self._effects,
            checks=self._checks,
            database_failures=database,
            output_array=self._output_array,
            execution=ExecutionState(
                mode=self._mode,
                job=self._job,
                timeout=self._timeout,
                rate_limits=self._rate_limits,
                cache=self._cache,
                transaction=self._transaction,
                retry=self._retry,
                approval=self._approval,
                expiry=self._expiry,
                stream=self._stream,
                idempotency=self._idempotency,
                audit=self._audit,
                invalidates=self._invalidates,
            ),
            facets=facets,
        )


def operation() -> OperationDeclaration:
    return OperationDeclaration()


def scope_binding(
    target: SchemaFieldRefState, policy: Ref, name: str
) -> OperationScopeBindingState:
    """Bind a persisted Schema field to a named value provided by a Policy."""
    key = require_text(name, "scope value name")
    return OperationScopeBindingState(
        target=target,
        source=PolicyProvidedValueState(
            policy=as_decl_ref(policy, _POLICY, "scope Policy"),
            name=key,
        ),
    )
