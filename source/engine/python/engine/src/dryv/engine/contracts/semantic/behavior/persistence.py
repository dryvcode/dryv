from __future__ import annotations

from typing import Annotated, Literal, TypeAlias

from pydantic import Field, model_validator

from dryv.engine.contracts.semantic.foundation.common import CanonicalValue, ContractModel
from dryv.engine.contracts.semantic.foundation.refs import (
    ExpressionRef,
    FailureRef,
    OperationPortRef,
    PolicyRef,
    SchemaFieldRef,
    SchemaRef,
)


class InputAssignment(ContractModel):
    kind: Literal["input"]
    port: OperationPortRef


class PolicyAssignment(ContractModel):
    kind: Literal["policy"]
    policy: PolicyRef
    name: str = Field(min_length=1)


class LiteralAssignment(ContractModel):
    kind: Literal["literal"]
    value: CanonicalValue


class GeneratedAssignment(ContractModel):
    kind: Literal["uuid", "now", "default"]


class IncrementAssignment(ContractModel):
    """`field = field + by` in an update: a version bump or a counter, applied by the store, not read first."""

    kind: Literal["increment"]
    by: int = 1

    @model_validator(mode="after")
    def nonzero(self) -> IncrementAssignment:
        if self.by == 0:
            raise ValueError("an increment must not be zero")
        return self


Assignment: TypeAlias = Annotated[
    InputAssignment
    | PolicyAssignment
    | LiteralAssignment
    | GeneratedAssignment
    | IncrementAssignment,
    Field(discriminator="kind"),
]


class MutationSelector(ContractModel):
    field: SchemaFieldRef
    value: Assignment


class MutationAssignment(ContractModel):
    field: SchemaFieldRef
    value: Assignment


class Mutation(ContractModel):
    kind: Literal["create", "update", "delete", "soft-delete"]
    target: SchemaRef
    select: list[MutationSelector] = Field(default_factory=list)
    set: list[MutationAssignment] = Field(default_factory=list)
    returning: SchemaRef | None = None
    envelope: str | None = Field(default=None, min_length=1)
    missing: FailureRef | None = None
    on_conflict: Literal["ignore", "update"] | None = None
    on_missing: Literal["succeed"] | None = None

    @model_validator(mode="after")
    def validate_shape(self) -> Mutation:
        if self.on_conflict and self.kind != "create":
            raise ValueError("on_conflict requires create")
        if self.on_conflict == "ignore" and self.returning:
            raise ValueError("ignoring a conflict cannot promise a returned row")
        if self.on_missing and (self.kind == "create" or self.missing or self.returning):
            raise ValueError(
                "succeed on missing requires an update or delete without missing failure or returning row"
            )
        if self.kind == "create" and self.select:
            raise ValueError("create cannot select existing rows")
        if self.kind != "create" and not self.select:
            raise ValueError("update and delete require an explicit selector")
        if self.kind == "delete" and self.set:
            raise ValueError("hard delete cannot assign fields")
        if self.kind != "delete" and not self.set:
            raise ValueError("create and update require explicit assignments")
        return self


class OperationCheck(ContractModel):
    rule: ExpressionRef
    failure: FailureRef


DatabaseFailureKind: TypeAlias = Literal[
    "not-null", "foreign-key", "referenced", "unique", "check", "exclusion"
]


class DatabaseFailureBinding(ContractModel):
    kind: DatabaseFailureKind
    failure: FailureRef
    field: SchemaFieldRef | None = None
    constraint: str | None = Field(default=None, min_length=1)
