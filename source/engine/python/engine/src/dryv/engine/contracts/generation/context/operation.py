from __future__ import annotations

from typing import Annotated, Literal, TypeAlias

from pydantic import Field, RootModel

from dryv.engine.contracts.generation.context.classification import (
    HttpInputClassificationContext,
    HttpMethodClassificationContext,
    HttpPathSegmentClassificationContext,
    RepresentationClassificationContext,
)
from dryv.engine.contracts.generation.context.common import (
    ContextModel,
    NameContext,
    NoteContext,
    OwnedSemanticContext,
    SemanticLinkContext,
)
from dryv.engine.contracts.generation.context.metadata.structural import ApplicationRelayContext
from dryv.engine.contracts.generation.context.persistence import PersistenceContext
from dryv.engine.contracts.generation.context.read_plan import (
    ReadPlanQueryContext,
    ReadPlanWriteContext,
)
from dryv.engine.contracts.generation.context.values import (
    OperationInputContext,
    OperationOutputContext,
    OperationPortLinkContext,
    SemanticValueContext,
)
from dryv.engine.contracts.semantic.behavior.operations import AuditField, JobState

OperationRole: TypeAlias = Literal[
    "create",
    "update",
    "delete",
    "detail",
    "list",
    "search",
    "validate",
    "transform",
    "action",
]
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
HttpInputKind: TypeAlias = Literal[
    "path",
    "query",
    "query-object",
    "header",
    "cookie",
    "precondition",
    "body",
    "multipart",
    "form",
]


class SecondsContext(ContextModel):
    seconds: int | None


class RateLimitContext(ContextModel):
    limit: int
    window: SecondsContext
    # Exactly one is set: `trusted` names a runtime value, `key` an operation input.
    trusted: str | None
    key: OperationPortLinkContext | None


class RetryContext(ContextModel):
    attempts: int
    backoff: SecondsContext | None
    growth: Literal["fixed", "exponential"] | None = None
    ceiling: SecondsContext | None = None
    deadline: Literal["attempt", "call"] | None = None


class StreamResumeContext(ContextModel):
    kind: Literal["reopen", "cursor"]
    cursor: str | None = None


class StreamLimitsContext(ContextModel):
    message_bytes: int | None = None
    messages: int | None = None
    idle: SecondsContext | None = None
    buffer: int | None = None
    pressure: Literal["wait", "fail"] | None = None
    half_close: Literal["allowed", "refused"] | None = None
    partial: Literal["failure", "end"] | None = None
    resume: StreamResumeContext | None = None


class OperationPolicyRequirementContext(ContextModel):
    """Passing one of `any_of` satisfies this requirement; it has one entry unless authored so."""

    any_of: list[SemanticLinkContext]


class OperationAccessContext(ContextModel):
    authenticated: bool
    policies: list[OperationPolicyRequirementContext]


class OperationScopeTargetContext(ContextModel):
    schema_: SemanticLinkContext = Field(validation_alias="schema", serialization_alias="schema")
    field: NameContext


class OperationScopeSourceContext(ContextModel):
    policy: SemanticLinkContext
    name: NameContext
    value: SemanticValueContext


class OperationScopeStepContext(ContextModel):
    schema_: SemanticLinkContext = Field(validation_alias="schema", serialization_alias="schema")
    field: NameContext


class OperationScopeRelatedContext(ContextModel):
    through: list[OperationScopeStepContext]
    target: OperationScopeTargetContext


class OperationScopeBindingContext(ContextModel):
    # Exactly one is set. `target` is a field of the operation's own record; `related` is one
    # reached through relations; `alternative` is one of several of which a record must match
    # one. A template that reads only `target` fails to render the other two.
    target: OperationScopeTargetContext | None
    related: OperationScopeRelatedContext | None
    alternative: OperationScopeRelatedContext | None
    source: OperationScopeSourceContext


class OperationScopeClientFieldContext(ContextModel):
    # Null means the Operation takes the input Schema as its single named input.
    port: NameContext | None
    name: NameContext


class OperationScopeContext(ContextModel):
    bindings: list[OperationScopeBindingContext]
    client_fields: list[OperationScopeClientFieldContext]


class OperationTransactionContext(ContextModel):
    required: bool | None


class OperationAuditContext(ContextModel):
    required: bool | None
    fields: list[AuditField]


class OperationIdempotencyContext(ContextModel):
    key: OperationPortLinkContext | None
    client: bool
    caller: bool
    tenant: OperationScopeSourceContext | None
    retention: SecondsContext | None


class OperationCacheContext(ContextModel):
    ttl: SecondsContext
    shared: bool


class OperationJobContext(ContextModel):
    inspect: Literal["submitter"]
    cancel: Literal["submitter"]
    recovery: Literal["resume-queued"]
    progress: Literal["units"]
    states: list[JobState]


class OperationExecutionContext(ContextModel):
    job: OperationJobContext | None
    mode: Literal["sync", "async"]
    timeout: SecondsContext
    rate_limits: list[RateLimitContext]
    cache: OperationCacheContext | None
    transaction: OperationTransactionContext
    retry: RetryContext | None
    idempotency: OperationIdempotencyContext
    approval: list[OperationPortLinkContext]
    expiry: SecondsContext | None = None
    stream: StreamLimitsContext | None = None
    audit: OperationAuditContext
    invalidates: list[SemanticLinkContext]


class RepresentationContext(ContextModel):
    is_: RepresentationClassificationContext = Field(
        default_factory=RepresentationClassificationContext,
        validation_alias="is",
        serialization_alias="is",
    )
    kind: RepresentationKind
    media_type: str | None


class HttpInputBindingContext(ContextModel):
    is_: HttpInputClassificationContext = Field(
        default_factory=HttpInputClassificationContext,
        validation_alias="is",
        serialization_alias="is",
    )
    port: OperationPortLinkContext
    kind: HttpInputKind
    name: str | None
    confirmed_by: str | None
    representation: RepresentationContext | None


class HttpResponseHeaderContext(ContextModel):
    name: str
    field_name: NameContext | None = None
    value: str | None
    field: str | None


class HttpFileContext(ContextModel):
    content: str
    file_name: str | None
    content_type: str | None


class HttpOutputBindingContext(ContextModel):
    port: OperationPortLinkContext
    member: str | None
    member_name: NameContext | None = None
    status: int
    representations: list[RepresentationContext]
    headers: list[HttpResponseHeaderContext]
    entity_tag: str | None
    paging: Literal["body", "link-header"]
    file: HttpFileContext | None
    exclude: list[str]


class HttpFailureBindingContext(ContextModel):
    failure: SemanticLinkContext
    status: int
    representation: RepresentationContext | None


class HttpPathSegmentContext(ContextModel):
    is_: HttpPathSegmentClassificationContext = Field(
        default_factory=HttpPathSegmentClassificationContext,
        validation_alias="is",
        serialization_alias="is",
    )
    kind: Literal["literal", "parameter"]
    literal: str | None
    parameter: NameContext | None


class HttpPathContext(ContextModel):
    local: str | None
    effective: str | None
    segments: list[HttpPathSegmentContext]


class HttpInputGroupsContext(ContextModel):
    path: list[HttpInputBindingContext]
    query: list[HttpInputBindingContext]
    query_object: list[HttpInputBindingContext]
    header: list[HttpInputBindingContext]
    cookie: list[HttpInputBindingContext]
    precondition: list[HttpInputBindingContext]
    body: list[HttpInputBindingContext]
    multipart: list[HttpInputBindingContext]
    form: list[HttpInputBindingContext]


class HttpCredentialContext(ContextModel):
    kind: Literal["cookie", "bearer"]
    name: str | None
    max_age: int | None
    same_site: Literal["lax", "strict", "none"] | None


class HttpCredentialIssueContext(ContextModel):
    cookie: HttpCredentialContext
    field: str


class QueryStyleContext(ContextModel):
    arrays: Literal["repeat", "comma", "brackets"]
    objects: Literal["flat", "deep"]
    dates: Literal["iso", "epoch"]


class HttpFacetContext(ContextModel):
    tags: list[str]
    roles: list[str]
    notes: list[NoteContext]
    is_: HttpMethodClassificationContext = Field(
        default_factory=HttpMethodClassificationContext,
        validation_alias="is",
        serialization_alias="is",
    )
    method: HttpMethod | None
    # The success status: the written one, else 204 without output, 201 for a create, else 200.
    status: int
    path: HttpPathContext
    inputs: list[HttpInputBindingContext]
    body_is_input: bool
    input_groups: HttpInputGroupsContext
    outputs: list[HttpOutputBindingContext]
    failures: list[HttpFailureBindingContext]
    auth: list[HttpCredentialContext]
    issue: list[HttpCredentialIssueContext]
    clear: list[HttpCredentialContext]
    origin: Literal["any"] | None
    query_style: QueryStyleContext


class WebSocketFacetContext(ContextModel):
    tags: list[str]
    roles: list[str]
    notes: list[NoteContext]
    path: HttpPathContext
    recheck: SecondsContext | None = None


class RpcFacetContext(ContextModel):
    """`method` is the explicit method, or `<feature>.<operation>` when the facet names none."""

    tags: list[str]
    roles: list[str]
    notes: list[NoteContext]

    method: str


class IntervalScheduleContext(ContextModel):
    kind: Literal["interval"]
    every: SecondsContext


class DailyScheduleContext(ContextModel):
    kind: Literal["daily"]
    hour: int
    minute: int
    time_zone: str
    skipped: Literal["after", "skip"] | None = None
    repeated: Literal["first", "second", "both"] | None = None


ScheduleNode: TypeAlias = Annotated[
    IntervalScheduleContext | DailyScheduleContext,
    Field(discriminator="kind"),
]


class ScheduleContext(RootModel[ScheduleNode]):
    """Finite renderer-neutral schedule variant."""


class ScheduleFacetContext(ContextModel):
    tags: list[str]
    roles: list[str]
    notes: list[NoteContext]
    identity: Literal["system"]
    schedule: ScheduleContext
    authority: Literal["system"] | None = None
    overlap: Literal["skip", "queue", "allow"] | None = None
    missed: Literal["skip", "catch-up", "merge"] | None = None
    batch: int | None = None


class OperationFacetsContext(ContextModel):
    http: HttpFacetContext | None
    websocket: WebSocketFacetContext | None
    rpc: RpcFacetContext | None
    schedule: ScheduleFacetContext | None


class OperationEmissionContext(ContextModel):
    """An Event the Operation emits, with the Event's payload; one entry per `emits` Event."""

    event: SemanticLinkContext
    payload: SemanticValueContext | None


class OperationFailureFieldContext(ContextModel):
    failure: SemanticLinkContext
    input: OperationPortLinkContext


class OperationPagingFieldContext(ContextModel):
    role: str
    field: str


class OperationPagingContext(ContextModel):
    kind: Literal["keyset", "offset", "pages"]
    inputs: list[OperationPagingFieldContext]
    outputs: list[OperationPagingFieldContext]
    default_limit: int | None
    max_limit: int


class OperationContext(OwnedSemanticContext):
    participants: list[OperationContext] = Field(default_factory=list)
    name_shared: bool
    input_json_schema: str | None = None
    output_json_schema: str | None = None
    implementation: Literal["provider", "query", "rank", "service"] | None = None
    extends: SemanticLinkContext | None
    lineage: list[SemanticLinkContext]
    relay: ApplicationRelayContext | None
    role: OperationRole | None
    input: OperationInputContext | None
    output: OperationOutputContext | None
    failure_set: list[str]
    failures: list[SemanticLinkContext]
    failure_fields: list[OperationFailureFieldContext]
    emits: list[SemanticLinkContext]
    emissions: list[OperationEmissionContext]
    access: OperationAccessContext
    across: list[SemanticLinkContext]
    scope: OperationScopeContext | None
    paging: OperationPagingContext | None
    owns: str | None
    owns_output: str | None
    cost: Literal["cheap", "costly"] | None = None
    # The read and the write behind the operation, as typed plans.
    read: ReadPlanQueryContext | None
    write: ReadPlanWriteContext | None
    execution: OperationExecutionContext
    facets: OperationFacetsContext
    persistence: PersistenceContext | None
