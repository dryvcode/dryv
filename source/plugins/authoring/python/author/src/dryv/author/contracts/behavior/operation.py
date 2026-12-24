"""Typed authored behavior operation contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, TypeAlias

from dryv.author.contracts.behavior.event import EventEmissionState
from dryv.author.contracts.foundation.common import (
    CanonicalValue,
    DeclRef,
    DurationState,
    NoteState,
    OperationPortRefState,
    SchemaFieldRefState,
)
from dryv.author.contracts.interface.facets import OperationFacetsState
from dryv.author.contracts.persistence.read import QueryRelationState
from dryv.author.contracts.persistence.stores import StoreReferenceState
from dryv.author.contracts.schema.fields import FieldArrayState


@dataclass(frozen=True, slots=True)
class ValuePortState:
    value: DeclRef
    name: str | None = None
    optional: Literal[True] | None = None
    sensitive: Literal[True] | None = None
    stream: Literal[True] | None = None
    array: FieldArrayState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicyEitherState:
    either: tuple[DeclRef, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class AccessState:
    authenticated: bool = False
    policies: tuple[DeclRef | PolicyEitherState, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicyProvidedValueState:
    policy: DeclRef
    name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class OperationScopeBindingState:
    target: SchemaFieldRefState
    source: PolicyProvidedValueState
    through: tuple[QueryRelationState, ...] | None = None
    any_of: Literal[True] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class OperationScopeState:
    bindings: tuple[OperationScopeBindingState, ...]


@dataclass(frozen=True, slots=True)
class TrustedKeyState:
    """A named trusted runtime value, never taken from a request input."""

    trusted: str


@dataclass(frozen=True, slots=True)
class RateLimitState:
    limit: int
    window: DurationState
    key: TrustedKeyState | OperationPortRefState


@dataclass(frozen=True, slots=True)
class CacheState:
    ttl: DurationState
    shared: bool = False


@dataclass(frozen=True, slots=True)
class RequiredState:
    required: bool = True


@dataclass(frozen=True, slots=True, kw_only=True)
class RetryState:
    max_attempts: int
    backoff: DurationState | None = None
    growth: Literal["fixed", "exponential"] | None = None
    ceiling: DurationState | None = None
    deadline: Literal["attempt", "call"] | None = None


@dataclass(frozen=True, slots=True)
class IdempotencyState:
    key: OperationPortRefState | Literal["client"]
    boundary: PolicyProvidedValueState | Literal["caller"]
    retention: DurationState


@dataclass(frozen=True, slots=True, kw_only=True)
class BackgroundJobState:
    inspect: Literal["submitter"] = "submitter"
    cancel: Literal["submitter"] = "submitter"
    progress: Literal["units"] = "units"
    recovery: Literal["resume-queued"] = "resume-queued"


@dataclass(frozen=True, slots=True, kw_only=True)
class StreamResumeState:
    kind: Literal["reopen", "cursor"]
    cursor: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class StreamLimitsState:
    message_bytes: int | None = None
    messages: int | None = None
    idle: DurationState | None = None
    buffer: int | None = None
    pressure: Literal["wait", "fail"] | None = None
    half_close: Literal["allowed", "refused"] | None = None
    partial: Literal["failure", "end"] | None = None
    resume: StreamResumeState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ExecutionState:
    job: BackgroundJobState | None = None
    mode: Literal["sync", "async"] = "sync"
    timeout: DurationState | None = None
    rate_limits: tuple[RateLimitState, ...] = ()
    cache: CacheState | None = None
    transaction: RequiredState | None = None
    retry: RetryState | None = None
    approval: tuple[OperationPortRefState, ...] | None = None
    expiry: DurationState | None = None
    stream: StreamLimitsState | None = None
    idempotency: IdempotencyState | None = None
    audit: RequiredState | None = None
    invalidates: tuple[DeclRef, ...] = ()


@dataclass(frozen=True, slots=True)
class QueryInputBindingState:
    port: OperationPortRefState
    kind: Literal["input"] = "input"


@dataclass(frozen=True, slots=True)
class QueryPolicyBindingState:
    source: PolicyProvidedValueState
    kind: Literal["policy"] = "policy"


QueryEnvelopeMember: TypeAlias = Literal[
    "rows", "total", "limit", "offset", "next", "facets", "pages", "page", "size"
]


@dataclass(frozen=True, slots=True)
class OperationQueryState:
    query: DeclRef
    parameters: dict[str, QueryInputBindingState | QueryPolicyBindingState]
    envelope: dict[str, QueryEnvelopeMember] | None = None
    missing: DeclRef | None = None


AssignmentKind: TypeAlias = Literal[
    "input", "policy", "literal", "uuid", "now", "default", "increment"
]

DatabaseFailureKind: TypeAlias = Literal[
    "not-null", "foreign-key", "referenced", "unique", "check", "exclusion"
]


@dataclass(frozen=True, slots=True)
class AssignmentState:
    kind: AssignmentKind
    port: OperationPortRefState | None = None
    policy: DeclRef | None = None
    name: str | None = None
    value: CanonicalValue = None
    by: int | None = None


@dataclass(frozen=True, slots=True)
class MutationFieldState:
    field: SchemaFieldRefState
    value: AssignmentState


@dataclass(frozen=True, slots=True)
class MutationState:
    kind: Literal["create", "update", "delete", "soft-delete"]
    target: DeclRef
    select: tuple[MutationFieldState, ...] = ()
    assignments: tuple[MutationFieldState, ...] = field(default=(), metadata={"key": "set"})
    returning: DeclRef | None = None
    envelope: str | None = None
    missing: DeclRef | None = None
    on_conflict: Literal["ignore", "update"] | None = None
    on_missing: Literal["succeed"] | None = None


@dataclass(frozen=True, slots=True)
class OperationCheckState:
    rule: DeclRef
    failure: DeclRef


@dataclass(frozen=True, slots=True)
class OperationFailureFieldState:
    failure: DeclRef
    input: OperationPortRefState


@dataclass(frozen=True, slots=True)
class DatabaseFailureState:
    kind: DatabaseFailureKind
    failure: DeclRef
    field: SchemaFieldRefState | None = None
    constraint: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class OperationEffectsState:
    reads: tuple[StoreReferenceState, ...] = ()
    writes: tuple[StoreReferenceState, ...] = ()
    external: bool = False
    transaction: Literal["participant", "forbidden"] = "forbidden"


@dataclass(frozen=True, slots=True, kw_only=True)
class OperationPagingState:
    kind: Literal["keyset", "offset", "pages"]
    inputs: dict[str, str]
    outputs: dict[str, str]
    max_limit: int
    default_limit: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class OperationState:
    cost: Literal["cheap", "costly"] | None = None
    effects: OperationEffectsState | None = None
    paging: OperationPagingState | None = None
    owns: str | None = None
    owns_output: str | None = None
    group: DeclRef | None = None
    feature: DeclRef | None = None
    extends: DeclRef | None = None
    abstract: Literal[True] | None = None
    tags: tuple[str, ...] | None = None
    roles: tuple[str, ...] | None = None
    notes: tuple[NoteState, ...] | None = None
    description: str | None = None
    role: str | None = None
    inputs: tuple[ValuePortState, ...] = ()
    outputs: tuple[ValuePortState, ...] = ()
    output_stream: bool = False
    failures: tuple[DeclRef, ...] = ()
    failure_fields: tuple[OperationFailureFieldState, ...] | None = None
    emissions: tuple[EventEmissionState, ...] | None = None
    emits: tuple[DeclRef, ...] = ()
    access: AccessState = AccessState()
    unknown_properties: Literal["reject", "strip", "keep"] | None = None
    scope: OperationScopeState | None = None
    across: tuple[DeclRef, ...] | None = None
    query: OperationQueryState | None = None
    mutation: MutationState | None = None
    checks: tuple[OperationCheckState, ...] | None = None
    database_failures: tuple[DatabaseFailureState, ...] | None = None
    output_array: Literal[True] | None = None
    execution: ExecutionState = ExecutionState()
    facets: OperationFacetsState = field(default_factory=OperationFacetsState)
