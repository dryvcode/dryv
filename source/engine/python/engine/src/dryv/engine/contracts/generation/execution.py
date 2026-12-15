"""Typed, content-addressed durable execution plans; no broker syntax or credentials."""

from __future__ import annotations

from typing import Annotated, Literal, TypeAlias

from pydantic import Field, RootModel

from dryv.engine.contracts.generation.context.persistence import PersistencePlan
from dryv.engine.contracts.generation.value_schema import ValueSchema as ValueSchema
from dryv.engine.contracts.semantic.behavior.execution import EventEmission
from dryv.engine.contracts.semantic.behavior.operations import EventDelivery, Idempotency
from dryv.engine.contracts.semantic.behavior.workflows import Workflow
from dryv.engine.contracts.semantic.foundation.common import CanonicalValue, ContractModel


class ExecutionStorePlan(ContractModel):
    name: str
    namespace: str


class OperationExecutionPlan(ContractModel):
    id: str
    persistence: PersistencePlan | None = None
    input_names: list[str]
    schema_input: bool
    input_schema: ValueSchema
    output_schema: ValueSchema
    emissions: list[EventEmission] = Field(default_factory=list)
    max_attempts: int = 1
    backoff: int = 0
    idempotency: Idempotency | None = None
    timeout: int | None = None
    authenticated: bool = False
    # Every entry must pass; one policy of an entry is enough.
    policies: list[list[str]] = Field(default_factory=list)
    emitted_events: list[str] = Field(default_factory=list)
    external: bool = False


class ListenerPlan(ContractModel):
    kind: Literal["operation", "workflow"]
    target: str


class EventExecutionPlan(ContractModel):
    id: str
    payload: ValueSchema
    delivery: EventDelivery
    listeners: list[ListenerPlan]


class WorkflowExecutionPlan(ContractModel):
    definition: Workflow
    input_schemas: list[ValueSchema]
    output_schemas: list[ValueSchema]


class ExecutionPlan(ContractModel):
    application: str
    coordinator: str
    stores: list[ExecutionStorePlan]
    operations: dict[str, OperationExecutionPlan]
    events: dict[str, EventExecutionPlan]
    workflows: dict[str, WorkflowExecutionPlan]


class ExecutionOrigin(ContractModel):
    principal: str | None = None
    attributes: dict[str, CanonicalValue] = Field(default_factory=dict)


class EventEnvelope(ContractModel):
    kind: Literal["event"] = "event"
    id: str
    event: str
    payload: CanonicalValue
    origin: ExecutionOrigin
    plan_digest: str
    causation: str | None = None


class PlanRecord(ContractModel):
    kind: Literal["plan"] = "plan"
    digest: str
    document: str


class ReceiptRecord(ContractModel):
    kind: Literal["receipt"] = "receipt"
    input_hash: str
    result: CanonicalValue
    invalidates: list[str] = Field(default_factory=list)


class JobRecord(ContractModel):
    reconciling: bool = False
    recovery: str | None = None
    undo_token: str | None = None
    kind: Literal["job"] = "job"
    target: str
    input: CanonicalValue
    input_hash: str
    plan_digest: str
    origin: ExecutionOrigin
    token: str | None = None
    attempts: int = 0
    result: CanonicalValue | None = None
    error: str | None = None


class ForkFrame(ContractModel):
    id: str
    fork: str
    join: str
    branch: str


class TokenRecord(ContractModel):
    compensation_recovery: str | None = None
    compensated: bool = False
    kind: Literal["token"] = "token"
    run: str
    step: str
    frames: list[ForkFrame] = Field(default_factory=list)
    history: dict[str, list[CanonicalValue]] = Field(default_factory=dict)


class RunRecord(ContractModel):
    kind: Literal["run"] = "run"
    workflow: str
    inputs: list[CanonicalValue]
    plan_digest: str
    origin: ExecutionOrigin
    parent_token: str | None = None
    outputs: list[CanonicalValue] | None = None
    error: str | None = None


class ForkRecord(ContractModel):
    kind: Literal["fork"] = "fork"
    run: str
    step: str
    join: str
    mode: Literal["all", "first-success"]
    branches: list[str]
    arrivals: dict[str, TokenRecord] = Field(default_factory=dict)
    winner: str | None = None
    continuation: TokenRecord


class CorrelationKey(ContractModel):
    path: list[str]
    value: CanonicalValue


class WaitRecord(ContractModel):
    kind: Literal["wait"] = "wait"
    run: str
    token: str
    event: str
    keys: list[CorrelationKey]
    timeout_at: str | None = None
    consumed: str | None = None


class OutboxRecord(ContractModel):
    kind: Literal["outbox"] = "outbox"
    topic: Literal["events", "commands"]
    message: EventEnvelope | str


class ActionRecord(ContractModel):
    kind: Literal["action"] = "action"
    actor: str
    reason: str
    action: Literal["retry", "cancel"]
    target: str


class IntakeRecord(ContractModel):
    kind: Literal["intake"] = "intake"
    envelope: EventEnvelope
    error: str


class PoisonRecord(ContractModel):
    kind: Literal["poison"] = "poison"
    message: str
    error: str


class RecoveryRecord(ContractModel):
    kind: Literal["recovery"] = "recovery"
    run: str
    trigger: Literal["failure", "cancel", "race"]
    fork: str | None = None
    winner: str | None = None
    done: list[str] = Field(default_factory=list)
    uncompensated: list[str] = Field(default_factory=list)
    pending_job: str | None = None
    error: str | None = None


ExecutionRecord: TypeAlias = Annotated[
    RecoveryRecord
    | IntakeRecord
    | PoisonRecord
    | PlanRecord
    | ReceiptRecord
    | JobRecord
    | TokenRecord
    | RunRecord
    | ForkRecord
    | WaitRecord
    | OutboxRecord
    | ActionRecord
    | EventEnvelope,
    Field(discriminator="kind"),
]


class ExecutionDocument(RootModel[ExecutionRecord]):
    pass
