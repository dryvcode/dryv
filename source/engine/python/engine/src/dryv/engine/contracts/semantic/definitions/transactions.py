"""Ordered database programs in the existing v1alpha1 query registry."""

from __future__ import annotations

from typing import ClassVar, Literal, TypeAlias

from pydantic import Field, ValidationInfo, field_validator, model_validator

from dryv.engine.contracts.semantic.behavior.operations import OperationScope
from dryv.engine.contracts.semantic.behavior.persistence import GeneratedAssignment
from dryv.engine.contracts.semantic.foundation.common import (
    CanonicalValue,
    ContractModel,
    RoledMetadata,
)
from dryv.engine.contracts.semantic.foundation.refs import (
    EventRef,
    ExpressionRef,
    FailureRef,
    FeatureRef,
    GroupRef,
    OperationRef,
    PolicyRef,
    SchemaRef,
    StoreRef,
    ValueRef,
)
from dryv.engine.contracts.semantic.foundation.roles import QUERY_ROLES

TransactionIsolation: TypeAlias = Literal[
    "read-committed", "repeatable-read", "serializable", "snapshot"
]


class TransactionValue(ContractModel):
    kind: Literal["input", "step", "policy", "literal", "object"]
    path: list[str] = Field(default_factory=list)
    step: str | None = None
    policy: PolicyRef | None = None
    name: str | None = None
    value: CanonicalValue | None = None
    fields: dict[str, TransactionValue] = Field(default_factory=dict)

    @field_validator("value", mode="before")
    @classmethod
    def literal(cls, value: object, info: ValidationInfo) -> object:
        return (
            CanonicalValue.model_validate(value)
            if info.data.get("kind") == "literal" and not isinstance(value, CanonicalValue)
            else value
        )

    @model_validator(mode="after")
    def shape(self) -> TransactionValue:
        if (self.kind == "step") != (self.step is not None):
            raise ValueError("step source requires only a step identity")
        if (self.kind == "policy") != (self.policy is not None and self.name is not None):
            raise ValueError("policy source requires policy and name")
        if self.kind != "policy" and (self.policy is not None or self.name is not None):
            raise ValueError("unexpected policy source fields")
        if (self.kind == "literal") != (self.value is not None):
            raise ValueError("literal source requires explicit value, including null")
        if self.kind != "object" and self.fields:
            raise ValueError("fields belong to object sources")
        if self.kind in {"literal", "object"} and self.path:
            raise ValueError("literal/object cannot dereference paths")
        return self


class TransactionSelector(ContractModel):
    """A field of a data step's record that must equal a value."""

    field: str = Field(min_length=1)
    value: TransactionValue


class TransactionAssignment(ContractModel):
    field: str = Field(min_length=1)
    value: TransactionValue | GeneratedAssignment


DATA_STEPS = frozenset({"get", "create", "update", "delete"})


class TransactionStep(ContractModel):
    name: str = Field(min_length=1, pattern=r"^[A-Za-z][A-Za-z0-9_]*$")
    kind: Literal[
        "call",
        "evaluate",
        "require",
        "branch",
        "savepoint",
        "get",
        "create",
        "update",
        "delete",
        "emit",
    ]
    operation: OperationRef | None = None
    rule: ExpressionRef | None = None
    failure: FailureRef | None = None
    output: ValueRef | None = None
    input: TransactionValue
    steps: list[TransactionStep] = Field(default_factory=list)
    otherwise: list[TransactionStep] = Field(default_factory=list)
    recover: list[FailureRef] = Field(default_factory=list)
    # Data steps: the record worked on, how it is found, what is stored, whose records may be
    # reached, and (as `failure`) the answer when there is no such record.
    target: SchemaRef | None = None
    select: list[TransactionSelector] = Field(default_factory=list)
    set: list[TransactionAssignment] = Field(default_factory=list)
    scope: OperationScope | None = None
    event: EventRef | None = None

    @model_validator(mode="after")
    def shape(self) -> TransactionStep:
        if (self.kind == "call") != (self.operation is not None):
            raise ValueError("call requires operation")
        if (self.kind in {"evaluate", "require", "branch"}) != (self.rule is not None):
            raise ValueError("expression step requires rule")
        data = self.kind in DATA_STEPS
        if self.kind == "require" and self.failure is None:
            raise ValueError("require needs a typed failure")
        if not data and self.kind != "require" and self.failure is not None:
            raise ValueError("only require and data steps name a failure")
        if data != (self.target is not None):
            raise ValueError("a data step names the record it works on")
        if (self.kind in {"get", "update", "delete"}) != bool(self.select):
            raise ValueError("get, update and delete find one record; other steps find none")
        if (self.kind in {"get", "update", "delete"}) and self.failure is None:
            raise ValueError("a step that finds a record names the failure for none")
        if (self.kind in {"create", "update"}) != bool(self.set):
            raise ValueError("only create and update store fields")
        if not data and self.scope is not None:
            raise ValueError("only data steps carry a scope")
        if data and (self.input.kind != "object" or self.input.fields):
            raise ValueError("a data step binds its values in select and set")
        if (self.kind == "emit") != (self.event is not None):
            raise ValueError("emit names its event")
        if (self.kind == "evaluate") != (self.output is not None):
            raise ValueError("evaluate requires an output type")
        if self.kind not in {"branch", "savepoint"} and self.steps:
            raise ValueError("only branch/savepoint contain steps")
        if self.kind != "branch" and self.otherwise:
            raise ValueError("otherwise belongs to branch")
        if self.kind != "savepoint" and self.recover:
            raise ValueError("recover belongs to savepoint")
        return self


class TransactionQuery(RoledMetadata):
    role_words: ClassVar[frozenset[str]] = QUERY_ROLES
    kind: Literal["transaction"] = "transaction"
    group: GroupRef
    feature: FeatureRef | None = None
    store: StoreRef
    isolation: TransactionIsolation | None = None
    read_only: bool = False
    input: SchemaRef
    output: SchemaRef
    steps: list[TransactionStep] = Field(min_length=1)
    result: TransactionValue
