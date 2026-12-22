from __future__ import annotations

from typing import Annotated, ClassVar, Literal, TypeAlias

from pydantic import Field, model_validator

from dryv.engine.contracts.semantic.behavior.paging import OperationPaging
from dryv.engine.contracts.semantic.definitions.queries import QueryRelation
from dryv.engine.contracts.semantic.definitions.schemas import FieldArray
from dryv.engine.contracts.semantic.definitions.types import TypeExpression
from dryv.engine.contracts.semantic.foundation.common import (
    ContractModel,
    RoledMetadata,
)
from dryv.engine.contracts.semantic.foundation.refs import (
    EventRef,
    ExpressionRef,
    FailureRef,
    FeatureRef,
    GroupRef,
    OperationPortRef,
    OperationRef,
    PolicyRef,
    QueryRef,
    SchemaFieldRef,
    SchemaRef,
    StoreRef,
    ValueRef,
    WorkflowRef,
)
from dryv.engine.contracts.semantic.foundation.roles import (
    EVENT_ROLES,
    FAILURE_ROLES,
    OPERATION_ROLES,
    POLICY_ROLES,
)
from dryv.engine.contracts.semantic.foundation.usage import Duration
from dryv.engine.contracts.semantic.interfaces.facets import OperationFacets

from .execution import EventEmission
from .persistence import DatabaseFailureBinding, Mutation, OperationCheck
from .ports import ValuePort
from .streams import StreamLimits

PolicyRole: TypeAlias = Literal[
    "authentication", "authorization", "ownership", "rate", "feature-flag"
]
EventRole: TypeAlias = Literal["domain", "integration", "notification"]
# At-least-once: the event is kept with the change that raised it and retried, so a reaction may run
# more than once. At-most-once: it is tried once and may be lost.
EventDelivery: TypeAlias = Literal["at-least-once", "at-most-once"]


class PolicyContext(ContractModel):
    requires: dict[str, ValueRef] | None = None
    provides: dict[str, ValueRef] | None = None


class PolicyProvidedValueRef(ContractModel):
    """Reference to one named value a Policy declares in ``context.provides``."""

    policy: PolicyRef
    name: str = Field(min_length=1)


class Policy(RoledMetadata):
    role_words: ClassVar[frozenset[str]] = POLICY_ROLES
    group: GroupRef
    role: PolicyRole | None = None
    feature: FeatureRef | None = None
    description: str | None = None
    context: PolicyContext | None = None
    # A policy is decided one way: `rule`, `decides` or `custom` handwritten logic. A policy that
    # only provides context is decided by the code that supplies it. Evaluation errors deny.
    rule: ExpressionRef | None = None
    decides: OperationRef | None = None
    custom: Literal[True] | None = None
    # Passing this policy also passes every policy it includes.
    includes: list[PolicyRef] | None = None


class Failure(RoledMetadata):
    role_words: ClassVar[frozenset[str]] = FAILURE_ROLES
    group: GroupRef
    feature: FeatureRef | None = None
    code: str = Field(min_length=1)
    description: str | None = None
    payload: TypeExpression | None = None


class EventOperationListener(ContractModel):
    kind: Literal["operation"] = "operation"
    operation: OperationRef


class EventWorkflowListener(ContractModel):
    kind: Literal["workflow"] = "workflow"
    workflow: WorkflowRef


EventListener: TypeAlias = Annotated[
    EventOperationListener | EventWorkflowListener,
    Field(discriminator="kind"),
]


class PolicyEither(ContractModel):
    """Passing any one of these policies is enough."""

    either: list[PolicyRef] = Field(min_length=2)

    @model_validator(mode="after")
    def normalize_members(self) -> PolicyEither:
        unique = {item.ref: item for item in self.either}
        if len(unique) != len(self.either):
            raise ValueError("either lists each policy once")
        object.__setattr__(self, "either", [unique[ref] for ref in sorted(unique)])
        return self


class Access(ContractModel):
    # None leaves it to a base; the closest operation that states it wins.
    authenticated: bool | None = None
    # Every entry must pass.
    policies: list[PolicyRef | PolicyEither] = Field(default_factory=list)

    @model_validator(mode="after")
    def normalize_policies(self) -> Access:
        object.__setattr__(self, "policies", sorted(self.policies, key=_policy_order))
        return self

    def requirements(self) -> list[list[PolicyRef]]:
        """Each entry as the policies of which one must pass."""

        return [item.either if isinstance(item, PolicyEither) else [item] for item in self.policies]

    def policy_refs(self) -> list[PolicyRef]:
        """Every policy an evaluation of this access may run."""

        return [ref for group in self.requirements() for ref in group]

    def required(self) -> frozenset[str]:
        """Policies that must pass themselves; a member of an either group need not."""

        return frozenset(group[0].ref for group in self.requirements() if len(group) == 1)

    def covers(self, other: Access) -> bool:
        """Whether a caller passing this access also satisfies the other's policies."""

        mine = [{item.ref for item in group} for group in self.requirements()]
        return all(
            any(group <= {item.ref for item in wanted} for group in mine)
            for wanted in other.requirements()
        )


def _policy_order(item: PolicyRef | PolicyEither) -> tuple[int, str]:
    if isinstance(item, PolicyEither):
        return (1, ",".join(ref.ref for ref in item.either))
    return (0, item.ref)


class OperationScopeBinding(ContractModel):
    """Bind a persisted Schema field to one trusted Policy-provided value."""

    target: SchemaFieldRef
    source: PolicyProvidedValueRef
    # Relations followed from the operation's record to the one holding `target`.
    through: list[QueryRelation] | None = Field(default=None, min_length=1)
    # A record matches when one of the `any_of` bindings does; all other bindings must match.
    any_of: Literal[True] | None = None

    def root_ref(self) -> str:
        """The schema whose records this binding limits."""

        return self.through[0].field.ref if self.through else self.target.ref


class OperationScope(ContractModel):
    """Trusted record constraints for an Operation selecting existing records."""

    bindings: list[OperationScopeBinding] = Field(min_length=1)

    @model_validator(mode="after")
    def normalize_bindings(self) -> OperationScope:
        object.__setattr__(
            self,
            "bindings",
            sorted(
                self.bindings,
                key=lambda binding: (
                    binding.target.ref,
                    binding.target.field,
                    binding.source.policy.ref,
                    binding.source.name,
                    binding.any_of is True,
                ),
            ),
        )
        return self


class LiveDelivery(ContractModel):
    """Stream an event to connected clients.

    A subscriber must be signed in and pass the policies to connect, and again before every
    delivery; the stream ends at the first refusal. `scope` limits each subscriber to the events
    whose payload matches the values their policies provide; `across` says on purpose that
    everyone who passes receives every occurrence.
    """

    path: str = Field(pattern=r"^/[^{}?#\s]*$")
    policies: list[PolicyRef | PolicyEither] = Field(min_length=1)
    scope: OperationScope | None = None
    across: Literal[True] | None = None

    @model_validator(mode="after")
    def one_reach(self) -> LiveDelivery:
        if (self.scope is None) == (self.across is None):
            raise ValueError("live delivery states exactly one of scope and across")
        object.__setattr__(self, "policies", sorted(self.policies, key=_policy_order))
        return self

    def access(self) -> Access:
        return Access(authenticated=True, policies=self.policies)


class Event(RoledMetadata):
    role_words: ClassVar[frozenset[str]] = EVENT_ROLES
    group: GroupRef
    role: EventRole | None = None
    feature: FeatureRef | None = None
    description: str | None = None
    payload: ValueRef | None = None
    delivery: EventDelivery
    live: LiveDelivery | None = None
    listeners: list[EventListener] = Field(default_factory=list)

    @model_validator(mode="after")
    def normalize_listeners(self) -> Event:
        def key(listener: EventListener) -> tuple[str, str]:
            if isinstance(listener, EventOperationListener):
                return (listener.kind, listener.operation.ref)
            return (listener.kind, listener.workflow.ref)

        unique: dict[tuple[str, str], EventListener] = {}
        for listener in self.listeners:
            unique[key(listener)] = listener
        object.__setattr__(self, "listeners", [unique[item] for item in sorted(unique)])
        return self


class TrustedKey(ContractModel):
    """A named, trusted runtime value. Never take it from a request input."""

    trusted: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]*$")


class RateLimit(ContractModel):
    key: TrustedKey | OperationPortRef
    limit: int = Field(gt=0)
    window: Duration


class Cache(ContractModel):
    ttl: Duration
    shared: bool = Field(default=False, strict=True)


class Transaction(ContractModel):
    required: bool = True


class Retry(ContractModel):
    """Repeat a failed attempt. `backoff` is the first delay; `growth` says how later delays follow."""

    max_attempts: int = Field(ge=1)
    backoff: Duration | None = None
    # fixed: every delay is `backoff`. exponential: each delay doubles the one before it.
    growth: Literal["fixed", "exponential"] | None = None
    # The longest delay between two attempts. Only meaningful with `backoff`.
    ceiling: Duration | None = None
    # Whether `timeout` bounds each attempt or the whole call, retries and delays included.
    deadline: Literal["attempt", "call"] | None = None


class Idempotency(ContractModel):
    """One effect per operation, trusted caller or tenant, and key within retention."""

    key: OperationPortRef | Literal["client"]
    boundary: PolicyProvidedValueRef | Literal["caller"]
    retention: Duration


AuditField: TypeAlias = Literal["operation", "time", "actor", "outcome", "request_id"]


class Audit(ContractModel):
    """Record only the fixed audit metadata. A request never supplies the actor or ID."""

    required: bool = Field(default=True, strict=True)


ExecutionMode: TypeAlias = Literal["sync", "async"]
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


JobState: TypeAlias = Literal[
    "queued", "running", "succeeded", "failed", "cancelled", "interrupted"
]


class BackgroundJob(ContractModel):
    """A durable run. Its result has the enclosing operation's output type."""

    inspect: Literal["submitter"] = "submitter"
    cancel: Literal["submitter"] = "submitter"
    recovery: Literal["resume-queued"] = "resume-queued"
    progress: Literal["units"] = "units"


class Execution(ContractModel):
    mode: ExecutionMode = "sync"
    job: BackgroundJob | None = None
    timeout: Duration | None = None
    rate_limits: list[RateLimit] = Field(default_factory=list)
    cache: Cache | None = None
    transaction: Transaction | None = None
    retry: Retry | None = None
    idempotency: Idempotency | None = None
    # A single-use decision for the operation, trusted caller, target and these input values.
    approval: list[OperationPortRef] | None = Field(default=None, min_length=1)
    # How long a decision stays valid. Only with `approval`.
    expiry: Duration | None = None
    stream: StreamLimits | None = None
    audit: Audit | None = None
    invalidates: list[OperationRef] = Field(default_factory=list)

    @model_validator(mode="after")
    def normalize_invalidates(self) -> Execution:
        object.__setattr__(self, "invalidates", sorted(self.invalidates, key=lambda item: item.ref))
        return self


UnknownProperties: TypeAlias = Literal["reject", "strip", "keep"]


class OperationInput(ContractModel):
    """An Operation's single input: named fields, or one schema whose fields are the input.

    Like a component's props, every value an operation receives has a name, so bindings and
    generated code use names, never positions.
    """

    fields: list[ValuePort] | None = None
    schema_: SchemaRef | None = Field(
        default=None, validation_alias="schema", serialization_alias="schema"
    )
    # Input properties the contract does not declare. Omission refuses them.
    unknown_properties: UnknownProperties | None = None

    @model_validator(mode="after")
    def validate_shape(self) -> OperationInput:
        if (self.fields is None) == (self.schema_ is None):
            raise ValueError("operation input declares exactly one of fields or schema")
        if self.fields is not None:
            if not self.fields:
                raise ValueError("operation input fields must not be empty")
            names = [port.name for port in self.fields]
            if any(name is None for name in names):
                raise ValueError("operation input fields must be named")
            if len(set(names)) != len(names):
                raise ValueError("operation input field names must be unique")
        return self


class OperationOutput(ContractModel):
    """An Operation's single result."""

    value: ValueRef
    array: FieldArray | None = None
    # The results arrive over time.
    stream: Literal[True] | None = None


class QueryInputBinding(ContractModel):
    kind: Literal["input"]
    port: OperationPortRef


class QueryPolicyBinding(ContractModel):
    kind: Literal["policy"]
    source: PolicyProvidedValueRef


QueryBinding: TypeAlias = Annotated[
    QueryInputBinding | QueryPolicyBinding, Field(discriminator="kind")
]


class OperationQuery(ContractModel):
    query: QueryRef
    parameters: dict[str, QueryBinding] = Field(default_factory=dict)
    envelope: (
        dict[
            str,
            Literal["rows", "total", "limit", "offset", "next", "facets", "pages", "page", "size"],
        ]
        | None
    ) = None
    missing: FailureRef | None = None


class OperationEffects(ContractModel):
    reads: list[StoreRef] = Field(default_factory=list)
    writes: list[StoreRef] = Field(default_factory=list)
    external: bool = False
    transaction: Literal["participant", "forbidden"] = "forbidden"

    @model_validator(mode="after")
    def participant(self) -> OperationEffects:
        if self.transaction == "participant" and self.external:
            raise ValueError("transaction participants cannot perform external effects")
        return self


class OperationFailureField(ContractModel):
    """The input a declared failure belongs to, so that it can be shown beside it."""

    failure: FailureRef
    input: OperationPortRef


class Operation(RoledMetadata):
    role_words: ClassVar[frozenset[str]] = OPERATION_ROLES
    # A planning hint about the work one call does. It never relaxes a bound or an access rule.
    cost: Literal["cheap", "costly"] | None = None
    effects: OperationEffects | None = None
    paging: OperationPaging | None = None
    # The input field that says who the records this operation creates belong to, for a flow that
    # runs before there is a signed-in caller. It replaces scope and across.
    owns: str | None = None
    # Or the output field whose value, filled by the handwritten body, is that owner.
    owns_output: str | None = None
    group: GroupRef
    feature: FeatureRef | None = None
    # One parent of the same kind. Only an abstract operation is a parent; it carries policies,
    # failures, execution and metadata, and the child writes the input, output and route.
    extends: OperationRef | None = None
    abstract: bool = False
    description: str | None = None
    role: OperationRole | None = None
    input: OperationInput | None = None
    output: OperationOutput | None = None
    failures: list[FailureRef] = Field(default_factory=list)
    failure_fields: list[OperationFailureField] | None = None
    emits: list[EventRef] = Field(default_factory=list)
    emissions: list[EventEmission] = Field(default_factory=list)
    access: Access = Field(default_factory=Access)
    scope: OperationScope | None = None
    # Owned schemas this operation reads or writes across owners, on purpose.
    across: list[SchemaRef] | None = None
    query: OperationQuery | None = None
    mutation: Mutation | None = None
    checks: list[OperationCheck] = Field(default_factory=list)
    database_failures: list[DatabaseFailureBinding] = Field(default_factory=list)
    execution: Execution = Field(default_factory=Execution)
    facets: OperationFacets = Field(default_factory=OperationFacets)

    def value_refs(self) -> list[tuple[str, ValueRef]]:
        """Every value the input and output refer to, with its IR-relative path."""
        refs: list[tuple[str, ValueRef]] = []
        if self.input is not None:
            if self.input.schema_ is not None:
                refs.append(("input/schema", self.input.schema_))
            for port in self.input.fields or []:
                refs.append((f"input/fields/{port.name}", port.value))
        if self.output is not None:
            refs.append(("output", self.output.value))
        return refs

    @model_validator(mode="after")
    def normalize_refs(self) -> Operation:
        if self.effects is not None and (self.query is not None or self.mutation is not None):
            raise ValueError("custom effects cannot override a declarative query or mutation body")
        object.__setattr__(self, "failures", sorted(self.failures, key=lambda item: item.ref))
        object.__setattr__(self, "emits", sorted(self.emits, key=lambda item: item.ref))
        return self
