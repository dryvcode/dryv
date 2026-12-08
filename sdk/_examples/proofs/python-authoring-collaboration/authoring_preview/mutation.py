"""Typed mutation assignments over the existing canonical persistence contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, Self, TypeVar

import dryv.author as author
from dryv.author.state import (
    AssignmentState,
    DatabaseFailureKind,
    DatabaseFailureState,
    DeclRef,
    HttpFailureState,
)

from .contexts import Context, ScalarSlot
from .contracts import Failure, Policy
from .foundation import Field, FieldInfo, ProjectionSchema, Schema, canonical_literal, schema_ref
from .interfaces import Representation
from .operations import InputField

T = TypeVar("T")
S = TypeVar("S", bound=Schema)
C = TypeVar("C", bound=Context)


@dataclass(frozen=True)
class Assignment(Generic[T]):
    raw: AssignmentState
    owner: DeclRef | None = None


def from_input(value: InputField[T]) -> Assignment[T]:
    return Assignment(author.from_input(value.port), value.port.operation)


def from_policy(policy: Policy[C], slot: ScalarSlot[T]) -> Assignment[T]:
    if slot.owner is not policy.context:
        raise author.AuthoringError("Assignment slot belongs to a different policy")
    return Assignment(author.from_policy(policy.ref, slot.name))


def literal_assignment(value: T) -> Assignment[T]:
    return Assignment(author.literal_assignment(canonical_literal(value)))


def generated_uuid() -> Assignment[str]:
    return Assignment(author.generated_uuid())


def current_instant() -> Assignment[str]:
    return Assignment(author.current_instant())


def increment(by: int = 1) -> Assignment[int]:
    return Assignment(author.increment(by))


def default_assignment(field: Field[T]) -> Assignment[T]:
    field.reference()
    return Assignment(author.default_assignment())


@dataclass(frozen=True)
class MutationField:
    field: FieldInfo
    value: AssignmentInfo


class AssignmentInfo:
    """Internal erased assignment contract retains ownership and canonical kind."""

    def __init__(self, raw: AssignmentState, owner: DeclRef | None) -> None:
        self.raw, self.owner = raw, owner


def assign(field: Field[T], value: Assignment[T]) -> MutationField:
    field.reference()
    return MutationField(field, AssignmentInfo(value.raw, value.owner))


class Mutation:
    def __init__(self, kind: str, target: type[Schema]) -> None:
        if kind not in {"create", "update", "delete", "soft-delete"}:
            raise author.AuthoringError("Unknown mutation kind")
        self.schema = target
        factories = {
            "create": author.mutation.create,
            "update": author.mutation.update,
            "delete": author.mutation.delete,
            "soft-delete": author.mutation.soft_delete,
        }
        self.raw = factories[kind](schema_ref(target))

    @classmethod
    def create(cls, target: type[Schema]) -> Mutation:
        return cls("create", target)

    @classmethod
    def update(cls, target: type[Schema]) -> Mutation:
        return cls("update", target)

    @classmethod
    def delete(cls, target: type[Schema]) -> Mutation:
        return cls("delete", target)

    @classmethod
    def soft_delete(cls, target: type[Schema]) -> Mutation:
        return cls("soft-delete", target)

    def bindings(self, values: tuple[MutationField, ...]) -> None:
        if len({item.field.name for item in values}) != len(values):
            raise author.AuthoringError("Duplicate mutation field assignment")
        for item in values:
            if item.field.owner is not self.schema:
                raise author.AuthoringError("Mutation field belongs to a different schema")

    def owners(self) -> tuple[DeclRef, ...]:
        state = self.raw.to_state()
        return tuple(
            item.value.port.operation
            for item in (*state.select, *state.assignments)
            if item.value.port is not None
        )

    def select(self, *values: MutationField) -> Self:
        self.bindings(values)
        self.raw.select(*(author.assign(item.field.reference(), item.value.raw) for item in values))
        return self

    def set(self, *values: MutationField) -> Self:
        self.bindings(values)
        self.raw.set(*(author.assign(item.field.reference(), item.value.raw) for item in values))
        return self

    def returning(
        self, schema: type[Schema] | ProjectionSchema, *, envelope: str | None = None
    ) -> Self:
        self.raw.returning(schema_ref(schema), envelope=envelope)
        return self

    def missing(self, failure: Failure) -> Self:
        self.raw.missing(failure.ref)
        return self


@dataclass(frozen=True)
class DatabaseFailure:
    raw: DatabaseFailureState


def database_failure(
    kind: DatabaseFailureKind,
    failure: Failure,
    *,
    field: FieldInfo | None = None,
    constraint: str | None = None,
) -> DatabaseFailure:
    return DatabaseFailure(
        author.database_failure(
            kind,
            failure.ref,
            field=None if field is None else field.reference(),
            constraint=constraint,
        )
    )


@dataclass(frozen=True)
class HttpFailure:
    raw: HttpFailureState


def map_failure(
    failure: Failure, status: int, representation: Representation | None = None
) -> HttpFailure:
    return HttpFailure(
        author.map_failure(
            failure.ref, int(status), None if representation is None else representation.raw
        )
    )


class FailureProfile:
    def __init__(self) -> None:
        self.raw = author.failure_profile()

    def http(self, *values: HttpFailure) -> Self:
        self.raw.http(*(item.raw for item in values))
        return self

    def database(self, *values: DatabaseFailure) -> Self:
        self.raw.database(*(item.raw for item in values))
        return self


__all__ = [
    "Assignment",
    "DatabaseFailure",
    "FailureProfile",
    "HttpFailure",
    "Mutation",
    "MutationField",
    "assign",
    "current_instant",
    "database_failure",
    "default_assignment",
    "from_input",
    "from_policy",
    "generated_uuid",
    "increment",
    "literal_assignment",
    "map_failure",
]
